import {
  ArrowRight,
  BarChart3,
  ChartNoAxesCombined,
  Database,
  GitCompareArrows,
  History,
  Radar,
  Search,
} from 'lucide-react'
import { Link } from 'react-router-dom'
import './landing.css'

const capabilityCards = [
  {
    icon: Search,
    title: 'Player analytics',
    description:
      'Filter international players by format, country, and role with dedicated batting and bowling statistical views.',
    link: 'Explore players',
  },
  {
    icon: GitCompareArrows,
    title: 'Player comparison',
    description:
      'Evaluate two cricketers side by side using multi-axis attribute radars, format bars, and 5-year trajectories.',
    link: 'Compare players',
  },
  {
    icon: ChartNoAxesCombined,
    title: 'Performance prediction',
    description:
      'Explore scenario-based projection workflows across pitch conditions and opposition (ML pipeline in development).',
    link: 'View prediction flow',
  },
  {
    icon: History,
    title: 'Historical analytics',
    description:
      'Track scoring tempo evolution, phase run rates, dismissal modes, and pace-vs-spin economy shifts across eras.',
    link: 'Inspect eras',
  },
]

const methodCards = [
  {
    step: 'Stage 1',
    icon: Database,
    title: 'Historical cricket data',
    description:
      'Structured international match records segmented cleanly by Test, ODI, and T20I contexts, venue conditions, and player roles.',
  },
  {
    step: 'Stage 2',
    icon: Radar,
    title: 'Machine learning',
    description:
      'Feature engineering across form windows, pitch profiles, and opposition matchups. Model training is currently in development.',
  },
  {
    step: 'Stage 3',
    icon: BarChart3,
    title: 'Performance insights',
    description:
      'Interactive charts, side-by-side comparisons, and transparent uncertainty intervals designed for analysts and cricket researchers.',
  },
]

const formatCards = [
  {
    label: 'FIVE-DAY FORMAT',
    title: 'Test Cricket',
    image: '/test-cricket-ground.webp',
    alt: "The pavilion and stands at Lord's Cricket Ground",
    description:
      'Evaluate session resilience, away-condition averages, and new-ball seam vulnerability across multi-day contests.',
  },
  {
    label: '50-OVER FORMAT',
    title: 'ODI Cricket',
    image: '/odi-cricket-ground.jpg',
    alt: 'Crowded Melbourne Cricket Ground during a World Cup final',
    description:
      'Analyse innings pacing, middle-overs strike rotation, and chase conversion across 50-over internationals.',
  },
  {
    label: '20-OVER FORMAT',
    title: 'T20I Cricket',
    image:
      'https://images.unsplash.com/photo-1512719994953-eabf50895df7?auto=format&fit=crop&w=900&q=85',
    alt: 'Cricket stadium under evening lights',
    description:
      'Measure powerplay intent, death-overs economy, and high-tempo boundary efficiency under match pressure.',
  },
]

function TrendChart() {
  return (
    <svg className="landing-chart" viewBox="0 0 320 142" role="img" aria-label="Illustrative scoring trend chart">
      <path d="M37 18H306M37 49H306M37 80H306M37 111H306" className="chart-grid" />
      <path d="M37 110L88 101L139 91L190 75L241 60L292 43" className="chart-line" />
      <path d="M37 119L88 111L139 103L190 95L241 88L292 80" className="chart-baseline" />
      {[['37', '110'], ['88', '101'], ['139', '91'], ['190', '75'], ['241', '60'], ['292', '43']].map(
        ([cx, cy]) => <circle key={cx} cx={cx} cy={cy} r="3.3" className="chart-point" />,
      )}
      <text x="3" y="21">6.5</text><text x="3" y="52">5.5</text>
      <text x="3" y="83">4.5</text><text x="3" y="114">3.5</text>
      <text x="34" y="136">2005</text><text x="132" y="136">2015</text><text x="276" y="136">2025</text>
    </svg>
  )
}

function RadarChart() {
  return (
    <svg className="landing-chart radar-chart" viewBox="0 0 320 142" role="img" aria-label="Illustrative player attribute radar chart">
      <path d="M160 24L208 59L190 112H130L112 59Z M160 41L193 65L181 101H139L127 65Z M160 58L177 70L171 89H149L143 70Z" className="radar-grid" />
      <path d="M160 37L193 63L181 96L146 102L125 63Z" className="radar-shape" />
      <text x="145" y="16">Consistency</text><text x="221" y="61">Power</text>
      <text x="201" y="121">Pace</text><text x="102" y="122">Spin</text>
      <text x="57" y="61">Conversion</text>
    </svg>
  )
}

function BarChart() {
  return (
    <svg className="landing-chart" viewBox="0 0 320 142" role="img" aria-label="Illustrative format comparison chart">
      <path d="M38 18H306M38 49H306M38 80H306M38 111H306" className="chart-grid" />
      <rect x="60" y="65" width="23" height="46" rx="3" className="bar-forest" />
      <rect x="88" y="34" width="23" height="77" rx="3" className="bar-sage" />
      <rect x="147" y="45" width="23" height="66" rx="3" className="bar-forest" />
      <rect x="175" y="42" width="23" height="69" rx="3" className="bar-sage" />
      <rect x="234" y="23" width="23" height="88" rx="3" className="bar-bronze" />
      <rect x="262" y="53" width="23" height="58" rx="3" className="bar-sage" />
      <text x="70" y="136">Test</text><text x="153" y="136">ODI</text><text x="238" y="136">T20I</text>
      <circle cx="185" cy="12" r="3" className="bar-sage" /><text x="193" y="15">Tempo</text>
      <circle cx="243" cy="12" r="3" className="bar-bronze" /><text x="251" y="15">Control</text>
    </svg>
  )
}

function LandingPage() {
  return (
    <main className="landing-shell">
      <section className="landing-hero" id="top">
        <header className="landing-header">
          <a className="landing-brand" href="#top" aria-label="Beyond XI home">
            <img src="/beyond-xi-logo-trim.png" alt="Beyond XI — Understand the game beyond the numbers." />
          </a>
          <nav className="landing-nav" aria-label="Landing page navigation">
            <a href="#platform">Platform</a>
            <a href="#features">Features</a>
            <a href="#about">About</a>
          </nav>
          <Link className="button button-bronze header-cta" to="/dashboard">
            Enter Dashboard <ArrowRight size={14} />
          </Link>
        </header>
        <div className="hero-image" aria-hidden="true" />
        <div className="hero-content">
          <span className="eyebrow hero-eyebrow"><i /> INTERNATIONAL CRICKET ANALYTICS</span>
          <h1>Understand the game<br />beyond the numbers.</h1>
          <p>
            BEYOND XI brings historical match intelligence, cross-format player evaluation,
            and transparent machine-learning workflows into a calm, authoritative analytical workspace.
          </p>
          <div className="hero-actions">
            <Link className="button button-bronze" to="/dashboard">
              Explore Dashboard <ArrowRight size={14} />
            </Link>
            <a className="button button-outline" href="#platform">Discover the Platform</a>
          </div>
        </div>
      </section>

      <section className="landing-section analytics-section" id="platform">
        <div className="section-heading heading-with-link">
          <div>
            <span className="eyebrow">ANALYTICAL CRAFT</span>
            <h2>See the patterns behind every innings.</h2>
            <p>Purpose-built visualizations for format splits, player attribute profiles, and era-by-era scoring evolution—without visual noise.</p>
          </div>
          <Link className="text-link" to="/dashboard">Open live dashboard <ArrowRight size={13} /></Link>
        </div>
        <div className="analytics-grid">
          <article className="visual-card">
            <div className="card-kicker"><span>HISTORICAL TRENDS</span><b>ILLUSTRATIVE</b></div>
            <h3>Scoring tempo by era</h3>
            <div className="chart-wrap"><TrendChart /></div>
            <p>Track phase run rates, boundary percentages, and era-adjusted scoring baselines over two decades.</p>
          </article>
          <article className="visual-card">
            <div className="card-kicker"><span>PLAYER COMPARISON</span><b>ILLUSTRATIVE</b></div>
            <h3>Attribute radar balance</h3>
            <div className="chart-wrap"><RadarChart /></div>
            <p>Contrast two cricketers side by side across batting control, pace handling, and conversion efficiency.</p>
          </article>
          <article className="visual-card">
            <div className="card-kicker"><span>FORMAT SPLITS</span><b>ILLUSTRATIVE</b></div>
            <h3>Strike rate vs. control</h3>
            <div className="chart-wrap"><BarChart /></div>
            <p>Separate multi-day patience from 50-over innings pacing and high-tempo T20I acceleration.</p>
          </article>
        </div>
      </section>

      <section className="landing-section capabilities-section" id="features">
        <div className="section-heading">
          <span className="eyebrow">CAPABILITIES</span>
          <h2>Four analytical modules, designed for depth.</h2>
        </div>
        <div className="capability-grid">
          {capabilityCards.map(({ icon: Icon, title, description, link }) => (
            <Link className="capability-card" key={title} to="/dashboard">
              <span className="capability-icon"><Icon size={16} strokeWidth={1.8} /></span>
              <h3>{title}</h3>
              <p>{description}</p>
              <span className="card-link">{link} <ArrowRight size={11} /></span>
            </Link>
          ))}
        </div>
      </section>

      <section className="landing-section methodology-section">
        <div className="section-heading">
          <span className="eyebrow">METHODOLOGY</span>
          <h2>From match archive to clear analytical insight.</h2>
        </div>
        <div className="method-grid">
          {methodCards.map(({ step, icon: Icon, title, description }) => (
            <article className="method-card" key={step}>
              <div className="method-meta"><span>{step}</span><Icon size={14} /></div>
              <h3>{title}</h3>
              <p>{description}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="landing-section formats-section">
        <div className="section-heading">
          <span className="eyebrow">FORMATS COVERED</span>
          <h2>Three formats. Three distinct analytical rhythms.</h2>
        </div>
        <div className="format-grid">
          {formatCards.map(({ label, title, image, alt, description }) => (
            <article className="format-card" key={title}>
              <img src={image} alt={alt} loading="lazy" />
              <div className="format-copy">
                <span className="format-label">{label}</span>
                <h3>{title}</h3>
                <p>{description}</p>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="landing-cta" id="about">
        <div>
          <h2>Go beyond the numbers.</h2>
          <p>Step inside the BEYOND XI workspace to explore player profiles, compare<br className="desktop-break" /> international careers, and inspect historical trends.</p>
        </div>
        <div className="cta-actions">
          <Link className="button button-bronze" to="/dashboard">Enter Dashboard <ArrowRight size={14} /></Link>
          <Link className="button button-dark-outline" to="/dashboard?page=about">Read Methodology</Link>
        </div>
      </section>

      <footer className="landing-footer">
        <div className="footer-about">
          <img className="footer-logo" src="/beyond-xi-logo-trim.png" alt="Beyond XI" />
          <p>Understand the game beyond the numbers. An international cricket performance analytics platform built for clarity and historical precision.</p>
        </div>
        <div className="footer-column">
          <strong>Navigation</strong>
          <a href="#platform">Platform</a>
          <a href="#features">Features</a>
          <Link to="/dashboard">Enter Dashboard</Link>
          <a href="#about">About the Project</a>
        </div>
        <div className="footer-column footer-design">
          <strong>Design &amp; Technology</strong>
          <span>Tailwind CSS · Manrope &amp; Inter Typography · Forest &amp; Sand Design System · Illustrative Prototype Dataset</span>
        </div>
      </footer>
    </main>
  )
}

export default LandingPage
