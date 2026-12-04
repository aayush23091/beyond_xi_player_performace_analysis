import {
  ArrowRight,
  CircleCheck,
  FlaskConical,
  LayoutDashboard,
  SlidersHorizontal,
  UsersRound,
} from 'lucide-react'

interface AboutProjectPageProps {
  onNavigate: (page: string) => void
}

const modules = [
  { label: 'Overview Dashboard', page: 'Overview' },
  { label: 'Player Explorer & Profile', page: 'Player Explorer' },
  { label: 'Player Comparison', page: 'Player Comparison' },
  { label: 'Performance Prediction', page: 'Performance Prediction' },
  { label: 'Historical Analytics', page: 'Historical Analytics' },
]

const technologyRows = [
  { label: 'Frontend', value: 'React · TypeScript · Tailwind CSS v4' },
  { label: 'Backend', value: 'Python · FastAPI (planned)' },
  { label: 'Data processing', value: 'Pandas · NumPy (planned)' },
  { label: 'Machine learning', value: 'Scikit-learn · XGBoost (planned)' },
  { label: 'Explainability & database', value: 'SHAP · PostgreSQL (planned)' },
]

function AboutProjectPage({ onNavigate }: AboutProjectPageProps) {
  return (
    <div className="mx-auto flex w-full max-w-[90rem] flex-col gap-4">
      <section className="surface-card flex items-center justify-between gap-6 px-6 py-5 max-sm:flex-col max-sm:items-start max-sm:px-5">
        <div className="min-w-0">
          <p className="text-micro font-medium uppercase tracking-[0.12em] text-bronze">
            Beyond XI · Platform overview
          </p>
          <h2 className="mt-1.5 max-w-2xl font-heading text-display font-semibold leading-tight tracking-tight text-ink sm:text-[1.75rem]">
            Understand the game
            <br className="max-sm:hidden" /> beyond the numbers.
          </h2>
          <p className="mt-2 max-w-3xl text-caption leading-relaxed text-muted sm:text-body">
            Beyond XI explores machine-learning-based prediction of individual player performance
            in international cricket using historical match data, including trends and comparison
            across Test, ODI and T20I with model explainability.
          </p>
        </div>
        <div
          aria-hidden="true"
          className="flex h-24 w-32 shrink-0 items-center justify-center rounded-panel border border-border-subtle bg-subtle text-sage max-sm:hidden"
        >
          <svg
            width="78"
            height="54"
            viewBox="0 0 78 54"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
          >
            <path d="M5 43H72" stroke="#D9D2C2" strokeWidth="1.2" />
            <path
              d="M9 39C22 23 37 15 57 16"
              stroke="#78917B"
              strokeWidth="1.5"
              strokeDasharray="1.5 3"
              strokeLinecap="round"
            />
            <circle cx="64" cy="17" r="2.7" fill="#B88A52" />
            <path d="M33 18V42M37 17V42M41 18V42" stroke="#45574D" strokeWidth="1.3" />
            <path d="M31 17H43" stroke="#45574D" strokeWidth="1.3" />
          </svg>
        </div>
      </section>

      <section aria-label="Project principles" className="grid gap-3 sm:grid-cols-3">
        <article className="surface-card p-4">
          <span className="mb-2 flex size-7 items-center justify-center rounded-control border border-border-subtle bg-sand text-olive-slate">
            <CircleCheck aria-hidden="true" size={15} strokeWidth={1.8} />
          </span>
          <h3 className="font-heading text-caption font-semibold text-ink">Data integrity first</h3>
          <p className="mt-1.5 text-micro leading-relaxed text-muted">
            Illustrative sample records are labelled as examples. Verified historical data is
            required before analysis or prediction.
          </p>
        </article>
        <article className="surface-card p-4">
          <span className="mb-2 flex size-7 items-center justify-center rounded-control border border-border-subtle bg-sand text-olive-slate">
            <SlidersHorizontal aria-hidden="true" size={15} strokeWidth={1.8} />
          </span>
          <h3 className="font-heading text-caption font-semibold text-ink">Format-aware metrics</h3>
          <p className="mt-1.5 text-micro leading-relaxed text-muted">
            Test, ODI and T20I performances are considered separately so unlike formats are not
            ranked together.
          </p>
        </article>
        <article className="surface-card p-4">
          <span className="mb-2 flex size-7 items-center justify-center rounded-control border border-border-subtle bg-sand text-olive-slate">
            <FlaskConical aria-hidden="true" size={15} strokeWidth={1.8} />
          </span>
          <h3 className="font-heading text-caption font-semibold text-ink">Transparent ML status</h3>
          <p className="mt-1.5 text-micro leading-relaxed text-muted">
            Prediction is a development goal, separate from verified career statistics. Model
            training and evaluation are pending.
          </p>
        </article>
      </section>

      <div className="grid min-w-0 gap-4 lg:grid-cols-[1fr_1.05fr]">
        <section className="surface-card p-4" aria-labelledby="modules-heading">
          <div className="mb-3">
            <h3 id="modules-heading" className="font-heading text-title font-semibold text-ink">
              Platform modules
            </h3>
            <p className="mt-0.5 text-micro text-muted">
              Core analytical capabilities across the Beyond XI workspace
            </p>
          </div>
          <ul className="divide-y divide-border-subtle">
            {modules.map(({ label, page }) => (
              <li key={page}>
                <button
                  type="button"
                  onClick={() => onNavigate(page)}
                  className="flex w-full items-center justify-between gap-3 py-2 text-left text-caption transition-colors hover:text-bronze focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
                >
                  <span className="font-medium text-ink">{label}</span>
                  <span className="inline-flex items-center gap-1 text-micro text-bronze">
                    Open <ArrowRight aria-hidden="true" size={11} />
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </section>

        <section className="surface-card p-4" aria-labelledby="technology-heading">
          <div className="mb-2">
            <h3 id="technology-heading" className="font-heading text-title font-semibold text-ink">
              Technology & methodology
            </h3>
            <p className="mt-0.5 text-micro text-muted">
              Implemented frontend · planned analysis stack
            </p>
          </div>
          <ul className="divide-y divide-border-subtle">
            {technologyRows.map(({ label, value }) => (
              <li
                key={label}
                className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 py-2"
              >
                <span className="text-caption text-ink">{label}</span>
                <span className="rounded-control bg-sand px-2 py-0.5 text-right text-micro text-muted">
                  {value}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-1 border-t border-border-subtle pt-2 text-micro leading-relaxed text-muted">
            Planned prediction pipeline; model training and evaluation are pending. Sample records
            are illustrative, not verified findings.
          </p>
        </section>
      </div>

      <section className="flex items-center justify-between gap-4 rounded-panel bg-forest px-4 py-4 text-white max-sm:flex-col max-sm:items-start sm:px-5">
        <div className="min-w-0">
          <h3 className="font-heading text-caption font-semibold">Ready to explore</h3>
          <p className="mt-0.5 max-w-xl text-micro leading-relaxed text-white/65">
            Browse international players, compare performance, or return to the overview.
          </p>
        </div>
        <div className="flex flex-wrap justify-end gap-2 max-sm:w-full max-sm:justify-start">
          <button
            type="button"
            onClick={() => onNavigate('Overview')}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-control border border-white/15 bg-white/5 px-3 text-micro transition-colors hover:bg-white/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            <LayoutDashboard aria-hidden="true" size={13} />
            Overview Dashboard
          </button>
          <button
            type="button"
            onClick={() => onNavigate('Player Explorer')}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-control bg-bronze px-3 text-micro font-medium text-white transition-colors hover:bg-bronze/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sage"
          >
            <UsersRound aria-hidden="true" size={13} />
            Open Player Explorer
            <ArrowRight aria-hidden="true" size={12} />
          </button>
        </div>
      </section>

    </div>
  )
}

export default AboutProjectPage
