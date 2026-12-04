import WelcomeBanner from './components/WelcomeBanner'
import KpiCards from './components/KpiCards'
import PerformanceTrends from './components/PerformanceTrends'
import TopPerformers from './components/TopPerformers'
import PredictionBanner from './components/PredictionBanner'

interface OverviewPageProps {
  onNavigate: (page: string) => void
}

function OverviewPage({ onNavigate }: OverviewPageProps) {
  return (
    <div className="mx-auto flex w-full max-w-[90rem] flex-col gap-4">
      <WelcomeBanner />
      <KpiCards />
      <div className="grid min-w-0 grid-cols-1 gap-4 xl:grid-cols-[1.4fr_1fr]">
        <PerformanceTrends />
        <TopPerformers onNavigate={onNavigate} />
      </div>
      <PredictionBanner onNavigate={onNavigate} />
    </div>
  )
}

export default OverviewPage
