import { ArrowRight, Home, RotateCcw } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useState } from 'react'
import './not-found.css'

type Delivery = {
  label: string
  runs: number
  wicket: boolean
}

const possibleDeliveries: Delivery[] = [
  { label: 'Dot ball', runs: 0, wicket: false },
  { label: 'Dot ball', runs: 0, wicket: false },
  { label: 'Single', runs: 1, wicket: false },
  { label: 'Single', runs: 1, wicket: false },
  { label: 'Two runs', runs: 2, wicket: false },
  { label: 'Two runs', runs: 2, wicket: false },
  { label: 'FOUR!', runs: 4, wicket: false },
  { label: 'FOUR!', runs: 4, wicket: false },
  { label: 'SIX!', runs: 6, wicket: false },
  { label: 'Bowled!', runs: 0, wicket: true },
]

function CricketScene() {
  return (
    <div className="not-found-scene" aria-hidden="true">
      <div className="not-found-scene-ring not-found-scene-ring-outer" />
      <div className="not-found-scene-ring not-found-scene-ring-inner" />
      <div className="not-found-scene-pitch">
        <span className="not-found-scene-crease" />
        <span className="not-found-scene-stumps"><i /><i /><i /><b /></span>
      </div>
      <span className="not-found-scene-ball"><i /></span>
    </div>
  )
}

function NotFoundPage() {
  const [deliveries, setDeliveries] = useState<Delivery[]>([])
  const score = deliveries.reduce((total, delivery) => total + delivery.runs, 0)
  const wickets = deliveries.filter((delivery) => delivery.wicket).length
  const balls = deliveries.length
  const hasWon = score >= 12
  const isOver = hasWon || balls >= 6 || wickets >= 2
  const lastDelivery = deliveries[deliveries.length - 1]

  let gameMessage = 'Face six balls and score 12 runs to win.'
  if (hasWon) {
    gameMessage = `Chase complete! You won with ${6 - balls} ${6 - balls === 1 ? 'ball' : 'balls'} to spare.`
  } else if (wickets >= 2) {
    gameMessage = 'Two wickets down — innings over. Fancy another over?'
  } else if (balls === 6) {
    gameMessage = `Over! You needed ${12 - score} more ${12 - score === 1 ? 'run' : 'runs'}. Try again?`
  } else if (lastDelivery) {
    gameMessage = lastDelivery.wicket
      ? 'Bowled! One wicket down — keep going.'
      : `${lastDelivery.label} ${lastDelivery.runs > 0 ? `+${lastDelivery.runs} runs` : ''}`.trim()
  }

  function playDelivery() {
    const delivery = possibleDeliveries[Math.floor(Math.random() * possibleDeliveries.length)]
    setDeliveries((current) => [...current, delivery])
  }

  function handleGameButton() {
    if (isOver) {
      setDeliveries([])
      return
    }

    playDelivery()
  }

  return (
    <main className="not-found-page">
      <header className="not-found-header">
        <Link to="/" className="not-found-brand" aria-label="Beyond XI home">
          <img src="/beyond-xi-logo-trim.png" alt="Beyond XI" />
        </Link>
        <Link to="/dashboard" className="not-found-dashboard-link">
          Explore dashboard <ArrowRight size={14} aria-hidden="true" />
        </Link>
      </header>

      <section className="not-found-content" aria-labelledby="not-found-title">
        <div className="not-found-copy">
          <span className="not-found-eyebrow"><i aria-hidden="true" /> OUT OF BOUNDS <span>·</span> ERROR 404</span>
          <p className="not-found-score">404</p>
          <h1 id="not-found-title">Looks like that ball went wide.</h1>
          <p className="not-found-description">
            We couldn’t find the page you’re looking for. It may have been moved, or that delivery
            simply missed the mark.
          </p>
          <div className="not-found-actions">
            <Link to="/" className="not-found-home-button">
              <Home size={15} aria-hidden="true" />
              Back to home
            </Link>
            <Link to="/dashboard" className="not-found-secondary-link">
              Open dashboard <ArrowRight size={14} aria-hidden="true" />
            </Link>
          </div>
          <CricketScene />
        </div>

        <section className="not-found-game" aria-labelledby="not-found-game-title">
          <div className="not-found-game-heading">
            <span className="not-found-game-kicker">A QUICK INNINGS</span>
            <span className="not-found-game-overs">6 BALLS · 12 TO WIN</span>
          </div>
          <h2 id="not-found-game-title">Fancy a little chase?</h2>
          <p className="not-found-game-description">Play each delivery and see if you can reach the target.</p>

          <div className="not-found-scoreboard" aria-label="Match score">
            <div className="not-found-score-stat">
              <span>YOUR SCORE</span>
              <strong>{score}<small> / 12</small></strong>
            </div>
            <div className="not-found-score-stat">
              <span>OVERS</span>
              <strong>{Math.floor(balls / 6)}.{balls % 6}</strong>
            </div>
            <div className="not-found-score-stat">
              <span>WICKETS</span>
              <strong>{wickets}<small> / 2</small></strong>
            </div>
          </div>

          <div className="not-found-game-scene" aria-hidden="true">
            <span className="not-found-game-boundary" />
            <span className="not-found-game-crease" />
            <span className="not-found-game-stumps"><i /><i /><i /><b /></span>
            <span
              key={balls}
              className={`not-found-game-ball${balls > 0 ? ' not-found-game-ball-moving' : ''}`}
            />
          </div>

          <p className="not-found-game-message" aria-live="polite">{gameMessage}</p>
          <button className="not-found-game-button" type="button" onClick={handleGameButton}>
            {isOver ? <RotateCcw size={15} aria-hidden="true" /> : <ArrowRight size={15} aria-hidden="true" />}
            {isOver ? 'Play again' : balls === 0 ? 'Face the first ball' : 'Play next ball'}
          </button>
        </section>
      </section>

      <footer className="not-found-footer">
        <span>BEYOND XI</span>
        <span>Understand the game beyond the numbers.</span>
      </footer>
    </main>
  )
}

export default NotFoundPage
