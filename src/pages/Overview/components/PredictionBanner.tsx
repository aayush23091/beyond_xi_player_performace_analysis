import { ArrowRight } from 'lucide-react'

interface PredictionBannerProps {
  onNavigate: (page: string) => void
}

function PredictionBanner({ onNavigate }: PredictionBannerProps) {
  return (
    <section className="flex flex-wrap items-center justify-between gap-4 rounded-panel bg-forest px-5 py-4 text-white sm:px-6">
      <div>
        <p className="text-micro font-medium uppercase tracking-wide text-bronze">Performance Prediction</p>
        <h2 className="mt-0.5 font-heading text-body font-medium text-white">
          Predict performance. Understand potential.
        </h2>
        <p className="mt-0.5 text-caption text-white/70">
          Explore machine-learning predictions of individual player performance.
        </p>
      </div>
      <button
        type="button"
        onClick={() => onNavigate('Performance Prediction')}
        className="inline-flex h-9 items-center gap-2 rounded-control bg-bronze px-4 text-caption font-medium text-forest transition-colors hover:bg-bronze/90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
      >
        Explore Predictions <ArrowRight aria-hidden="true" size={14} />
      </button>
    </section>
  )
}

export default PredictionBanner
