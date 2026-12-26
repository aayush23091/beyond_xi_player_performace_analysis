"""In-memory fakes for the players directory aggregation tests.

The production repository uses a single MongoDB aggregation pipeline with
``$match``, ``$lookup`` (with a sub-pipeline), ``$addFields``, ``$sort``,
``$facet``/``$count``, ``$skip``, ``$limit`` and ``$project``. These fakes
implement exactly those stages so unit tests exercise the real pipeline shape
without a database.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from typing import Any


def _matches(document: dict[str, Any], query: dict[str, Any]) -> bool:
    if not query:
        return True
    for field, condition in query.items():
        if field == "$or":
            if not any(_matches(document, branch) for branch in condition):
                return False
            continue
        if field == "source_names" and isinstance(condition, dict) and "$regex" in condition:
            pattern = condition["$regex"]
            flags = re.IGNORECASE if condition.get("$options") == "i" else 0
            names = document.get("source_names") or []
            if not any(re.search(pattern, name, flags) for name in names):
                return False
            continue
        if isinstance(condition, dict):
            value = document.get(field)
            for operator, operand in condition.items():
                if operator == "$ne" and value == operand:
                    return False
                if operator == "$gt" and not (
                    value is not None and value > operand
                ):
                    return False
                if operator == "$lt" and not (
                    value is not None and value < operand
                ):
                    return False
                if operator == "$in" and value not in operand:
                    return False
            continue
        if document.get(field) != condition:
            return False
    return True


def _project(document: dict[str, Any], projection: dict[str, Any]) -> dict[str, Any]:
    if not projection:
        return dict(document)
    if any(isinstance(value, (str, dict)) and not isinstance(value, bool) for value in projection.values()):
        # Computed projection such as ``{"value": "$batting_runs"}``.
        output: dict[str, Any] = {}
        for key, expression in projection.items():
            if key == "_id" and expression is False:
                continue
            if expression in (0, False):
                continue
            if expression in (1, True):
                output[key] = document.get(key)
            else:
                output[key] = _evaluate(expression, document)
        return output
    include = {key for key, flag in projection.items() if flag}
    if not include:
        return {
            key: value
            for key, value in document.items()
            if projection.get(key) is not False
        }
    return {key: document.get(key) for key in include if key != "_id"}


def _array_elem_at(value: Any, index: int) -> Any:
    if isinstance(value, list) and -len(value) <= index < len(value):
        return value[index]
    return None


class FakeAggregateCursor:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents

    def __aiter__(self) -> AsyncIterator[dict[str, Any]]:
        async def iterate() -> AsyncIterator[dict[str, Any]]:
            for document in self.documents:
                yield document

        return iterate()


class FakePlayerCursor:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents
        self.skip_count = 0
        self.limit_count: int | None = None

    def sort(self, field: str, direction: int) -> FakePlayerCursor:
        self.documents.sort(
            key=lambda document: document.get(field),
            reverse=direction < 0,
        )
        return self

    def skip(self, count: int) -> FakePlayerCursor:
        self.skip_count = count
        return self

    def limit(self, count: int) -> FakePlayerCursor:
        self.limit_count = count
        return self

    def __aiter__(self) -> AsyncIterator[dict[str, Any]]:
        async def iterate() -> AsyncIterator[dict[str, Any]]:
            documents = self.documents[self.skip_count :]
            if self.limit_count is not None:
                documents = documents[: self.limit_count]
            for document in documents:
                yield document

        return iterate()


class FakePlayerCollection:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents
        self.find_error: Exception | None = None
        self.find_one_error: Exception | None = None
        self.count_error: Exception | None = None
        self.aggregate_error: Exception | None = None
        self.find_query: dict[str, Any] | None = None
        self.find_projection: dict[str, Any] | None = None
        self.aggregate_pipelines: list[list[dict[str, Any]]] = []

    async def count_documents(self, query: dict[str, Any]) -> int:
        if self.count_error is not None:
            raise self.count_error
        return sum(1 for document in self.documents if _matches(document, query))

    def find(
        self,
        query: dict[str, Any],
        projection: dict[str, Any],
    ) -> FakePlayerCursor:
        if self.find_error is not None:
            raise self.find_error
        self.find_query = query
        self.find_projection = projection
        return FakePlayerCursor(
            [
                _project(document, projection)
                for document in self.documents
                if _matches(document, query)
            ]
        )

    async def find_one(
        self,
        query: dict[str, Any],
        projection: dict[str, Any],
    ) -> dict[str, Any] | None:
        if self.find_one_error is not None:
            raise self.find_one_error
        for document in self.documents:
            if _matches(document, query):
                return _project(document, projection)
        return None

    async def aggregate(self, pipeline: list[dict[str, Any]]) -> FakeAggregateCursor:
        if self.aggregate_error is not None:
            raise self.aggregate_error
        self.aggregate_pipelines.append(pipeline)
        documents = [dict(document) for document in self.documents]
        for stage in pipeline:
            documents = _apply_stage(documents, stage)
        return FakeAggregateCursor(documents)


class FakeDatabase:
    def __init__(
        self,
        players: FakePlayerCollection,
        statistics: FakePlayerCollection | None = None,
    ) -> None:
        self.players = players
        self.statistics = statistics or FakePlayerCollection([])

    def __getitem__(self, name: str) -> FakePlayerCollection:
        if name == "players":
            return self.players
        if name == "player_statistics":
            return self.statistics
        raise AssertionError(f"unexpected collection {name}")


def _apply_stage(
    documents: list[dict[str, Any]],
    stage: dict[str, Any],
) -> list[dict[str, Any]]:
    if "$match" in stage:
        return [document for document in documents if _matches(document, stage["$match"])]
    if "$lookup" in stage:
        return _apply_lookup(documents, stage["$lookup"])
    if "$addFields" in stage:
        return _apply_add_fields(documents, stage["$addFields"])
    if "$sort" in stage:
        return _apply_sort(documents, stage["$sort"])
    if "$skip" in stage:
        return documents[stage["$skip"] :]
    if "$limit" in stage:
        return documents[: stage["$limit"]]
    if "$project" in stage:
        return [_project(document, stage["$project"]) for document in documents]
    if "$count" in stage:
        if not documents:
            return []
        return [{stage["$count"]: len(documents)}]
    if "$facet" in stage:
        return _apply_facet(documents, stage["$facet"])
    raise AssertionError(f"unsupported stage {stage}")


_LOOKUP_COLLECTION: FakePlayerCollection | None = None


def set_lookup_collection(collection: FakePlayerCollection | None) -> None:
    """Register the collection used by ``$lookup`` during a test."""
    global _LOOKUP_COLLECTION
    _LOOKUP_COLLECTION = collection


def _apply_lookup(
    documents: list[dict[str, Any]],
    spec: dict[str, Any],
) -> list[dict[str, Any]]:
    if spec.get("from") != "player_statistics":
        raise AssertionError(f"unexpected lookup from {spec.get('from')}")
    collection = _LOOKUP_COLLECTION
    if collection is None:
        raise AssertionError("lookup collection not registered")
    local_field = spec["localField"]
    foreign_field = spec["foreignField"]
    sub_pipeline = spec.get("pipeline") or []
    lookup_collection = FakePlayerCollection(collection.documents)
    output: list[dict[str, Any]] = []
    for document in documents:
        joined = [
            candidate
            for candidate in lookup_collection.documents
            if candidate.get(foreign_field) == document.get(local_field)
        ]
        for stage in sub_pipeline:
            joined = _apply_stage(joined, stage)
        copy = dict(document)
        copy[spec["as"]] = joined
        output.append(copy)
    return output


def _apply_add_fields(
    documents: list[dict[str, Any]],
    spec: dict[str, Any],
) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    for document in documents:
        copy = dict(document)
        for field, expression in spec.items():
            copy[field] = _evaluate(expression, copy)
        output.append(copy)
    return output


def _resolve_path(document: dict[str, Any], path: str) -> Any:
    """Resolve a dotted field path, projecting through arrays like MongoDB."""
    current: Any = document
    for part in path.split("."):
        if isinstance(current, list):
            current = [
                item.get(part) if isinstance(item, dict) else None
                for item in current
            ]
        elif isinstance(current, dict):
            current = current.get(part)
        else:
            return None
    return current


def _evaluate(expression: Any, document: dict[str, Any]) -> Any:
    if isinstance(expression, str) and expression.startswith("$"):
        return _resolve_path(document, expression[1:])
    if isinstance(expression, dict):
        if "$arrayElemAt" in expression:
            array, index = expression["$arrayElemAt"]
            return _array_elem_at(_evaluate(array, document), index)
        if "$cond" in expression:
            condition, true_value, false_value = expression["$cond"]
            branch = true_value if _truthy(condition, document) else false_value
            return _evaluate(branch, document)
        if "$ne" in expression:
            left, right = expression["$ne"]
            return _evaluate(left, document) != _evaluate(right, document)
    return expression


def _truthy(expression: Any, document: dict[str, Any]) -> bool:
    if isinstance(expression, dict) and "$ne" in expression:
        left, right = expression["$ne"]
        return _evaluate(left, document) != _evaluate(right, document)
    return bool(_evaluate(expression, document))


def _apply_sort(
    documents: list[dict[str, Any]],
    spec: dict[str, Any],
) -> list[dict[str, Any]]:
    from functools import cmp_to_key

    keys = list(spec.items())

    def compare(left: dict[str, Any], right: dict[str, Any]) -> int:
        for field, direction in keys:
            left_value = left.get(field)
            right_value = right.get(field)
            if left_value == right_value:
                continue
            # Match MongoDB's missing/null ordering: null is lowest, so it
            # sorts first ascending and last descending.
            if left_value is None:
                return 1 if direction < 0 else -1
            if right_value is None:
                return -1 if direction < 0 else 1
            order = -1 if left_value < right_value else 1
            return order if direction > 0 else -order
        return 0

    return sorted(documents, key=cmp_to_key(compare))


def _apply_facet(
    documents: list[dict[str, Any]],
    spec: dict[str, Any],
) -> list[dict[str, Any]]:
    output: dict[str, Any] = {}
    for name, sub_pipeline in spec.items():
        facet_documents = list(documents)
        for stage in sub_pipeline:
            facet_documents = _apply_stage(facet_documents, stage)
        output[name] = facet_documents
    return [output]
