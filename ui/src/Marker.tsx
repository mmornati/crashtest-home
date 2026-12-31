import type { Look } from './model'

/** The target stuck on crash test dummies. It turns when the device works, and comes apart when it is lost. */
export function Marker({ look, size = 22 }: { look: Look; size?: number }) {
  return (
    <svg className={`marker marker-${look}`} width={size} height={size} viewBox="0 0 24 24" aria-hidden="true">
      {look === 'value' ? (
        <>
          <circle cx="12" cy="12" r="9.5" className="ring" />
          <path d="M12 2.5v4M12 17.5v4M2.5 12h4M17.5 12h4" className="cross" />
        </>
      ) : (
        <>
          <g className="a"><path d="M12 12V2a10 10 0 0 1 10 10z" className="dark" /></g>
          <g className="b"><path d="M12 12h10a10 10 0 0 1-10 10z" className="light" /></g>
          <g className="c"><path d="M12 12v10A10 10 0 0 1 2 12z" className="dark" /></g>
          <g className="d"><path d="M12 12H2A10 10 0 0 1 12 2z" className="light" /></g>
        </>
      )}
    </svg>
  )
}
