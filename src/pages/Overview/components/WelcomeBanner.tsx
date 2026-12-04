function WelcomeBanner() {
  return (
    <section className="surface-card flex min-h-[6.25rem] items-center justify-between gap-6 px-5 py-4 sm:px-6">
      <div>
        <h2 className="font-heading text-display font-semibold leading-tight tracking-tight text-ink">
          The game, in perspective.
        </h2>
        <p className="mt-1 text-caption text-muted">
          Explore international cricket performance through data intelligence.
        </p>
      </div>
      <div aria-hidden="true" className="hidden w-44 shrink-0 items-center justify-center text-sage sm:flex">
        <svg viewBox="0 0 180 52" className="h-12 w-full" fill="none">
          <path d="M4 13H176" stroke="#D9D2C2" strokeWidth="0.7" strokeDasharray="1 3" />
          <path
            d="M8 16C34 13 55 17 70 29C78 35 83 39 91 40"
            stroke="#78917B"
            strokeWidth="1.2"
            strokeDasharray="2 3"
            strokeLinecap="round"
          />
          <path d="M8 43L48 37L78 40L108 35L143 30L172 25" stroke="#D9D2C2" strokeWidth="1" />
          <path
            d="M91 40C108 34 119 27 139 20C152 16 163 13 172 11"
            stroke="#B88A52"
            strokeWidth="1.5"
          />
          <path d="M166 11V43M170 10V43M174 11V43" stroke="#D9D2C2" strokeWidth="0.8" />
          <circle cx="8" cy="16" r="2" fill="#78917B" />
          <circle cx="91" cy="40" r="2.4" fill="#B88A52" />
          <circle cx="172" cy="11" r="2.1" fill="#B88A52" />
        </svg>
      </div>
    </section>
  )
}

export default WelcomeBanner
