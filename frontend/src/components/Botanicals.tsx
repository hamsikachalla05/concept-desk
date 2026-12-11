/* Hand-drawn style botanical line art. All decorative: aria-hidden. */
import type { CSSProperties, SVGProps } from 'react'

type P = SVGProps<SVGSVGElement> & { animate?: boolean }

const stroke = { fill: 'none', strokeLinecap: 'round', strokeLinejoin: 'round' } as const

const draw = (delay: number, animate?: boolean): CSSProperties | undefined =>
  animate ? { strokeDasharray: 400, animation: `sprout 1.8s cubic-bezier(.22,1,.36,1) ${delay}s both` } : undefined

/** The logo mark: a single sprig with a small bloom. */
export function Sprig({ animate, ...p }: P) {
  return (
    <svg viewBox="0 0 40 48" aria-hidden="true" {...p}>
      <path d="M20 46 C20 34 19 24 21 13" stroke="#4F4824" strokeWidth="1.6" {...stroke} style={draw(0, animate)} />
      <path d="M20.3 31 C14 30 10 25 9.5 19.5 C15 20 19.5 24 20.3 31Z" fill="#928238" opacity=".9" />
      <path d="M20.6 24 C26 23 29.5 18.5 30 13.5 C25 14 21.3 18 20.6 24Z" fill="#6A6D51" opacity=".85" />
      <circle cx="21" cy="9.5" r="5" fill="#D5A18A" />
      <circle cx="21" cy="9.5" r="2" fill="#AA5C56" />
    </svg>
  )
}

/** A tall flowering stem with leaves — hero illustration. */
export function FlowerStem({ animate, ...p }: P) {
  return (
    <svg viewBox="0 0 220 340" aria-hidden="true" {...p}>
      <g stroke="#4F4824" strokeWidth="1.4" {...stroke}>
        <path d="M110 335 C108 280 104 230 112 170 C117 130 112 100 104 70" style={draw(0, animate)} />
        <path d="M110 260 C86 248 66 226 58 198" style={draw(0.3, animate)} />
        <path d="M108 222 C132 210 150 186 156 160" style={draw(0.45, animate)} />
        <path d="M58 198 C50 184 52 170 60 160" style={draw(0.7, animate)} />
      </g>
      {/* leaves */}
      <g style={animate ? { animation: 'fade-up .8s ease-out .9s both' } : undefined}>
        <path d="M110 290 C82 288 62 270 56 246 C82 246 104 262 110 290Z" fill="#928238" opacity=".85" />
        <path d="M110 290 C92 276 76 262 60 250" stroke="#4F4824" strokeWidth=".8" {...stroke} opacity=".6" />
        <path d="M112 240 C140 236 160 216 164 192 C140 194 118 212 112 240Z" fill="#6A6D51" opacity=".85" />
        <path d="M112 240 C130 226 146 210 160 196" stroke="#4F4824" strokeWidth=".8" {...stroke} opacity=".6" />
        <path d="M108 150 C88 146 76 130 74 112 C92 114 106 128 108 150Z" fill="#928238" opacity=".7" />
        <ellipse cx="58" cy="196" rx="7" ry="10" fill="#D4BDA7" transform="rotate(-25 58 196)" />
        <ellipse cx="156" cy="158" rx="6" ry="9" fill="#D4BDA7" transform="rotate(20 156 158)" />
      </g>
      {/* bloom */}
      <g transform="translate(104 62)">
      <g style={animate ? { animation: 'fade-up .9s ease-out 1.2s both' } : undefined}>
        {[0, 60, 120, 180, 240, 300].map((r) => (
          <path key={r} d="M0 0 C-10 -8 -10 -26 0 -32 C10 -26 10 -8 0 0Z" fill="#D5A18A" stroke="#AA5C56" strokeWidth=".8" transform={`rotate(${r})`} opacity=".95" />
        ))}
        {[30, 90, 150, 210, 270, 330].map((r) => (
          <path key={r} d="M0 0 C-6 -6 -6 -17 0 -21 C6 -17 6 -6 0 0Z" fill="#AA5C56" opacity=".55" transform={`rotate(${r})`} />
        ))}
        <circle r="6" fill="#651F18" />
        <circle r="2.2" fill="#D5A18A" />
      </g>
      </g>
      {/* buds */}
      <g style={animate ? { animation: 'fade-up .8s ease-out 1.4s both' } : undefined}>
        <path d="M60 160 C54 150 56 140 62 136 C68 142 68 152 60 160Z" fill="#653B42" opacity=".8" />
        <path d="M156 158 C150 148 152 138 158 134 C164 140 164 150 156 158Z" fill="#AA5C56" opacity=".75" />
      </g>
    </svg>
  )
}

export function Fern(p: P) {
  const { animate: _a, ...rest } = p
  void _a
  return (
    <svg viewBox="0 0 120 200" aria-hidden="true" {...rest}>
      <path d="M60 196 C60 140 58 80 66 8" stroke="#6A6D51" strokeWidth="1.2" {...stroke} />
      {Array.from({ length: 11 }).map((_, i) => {
        const y = 180 - i * 15
        const s = 1 - i * 0.07
        return (
          <g key={i}>
            <path d={`M${60 + i * 0.5} ${y} C${44} ${y - 4 * s} ${30 + i * 2} ${y - 14 * s} ${26 + i * 3} ${y - 22 * s}`} stroke="#928238" strokeWidth="1" {...stroke} />
            <path d={`M${60 + i * 0.5} ${y} C${76} ${y - 4 * s} ${90 - i * 2} ${y - 14 * s} ${94 - i * 3} ${y - 22 * s}`} stroke="#928238" strokeWidth="1" {...stroke} />
          </g>
        )
      })}
    </svg>
  )
}

/** Tiny four-point star used sparingly as punctuation. */
export function Sparkle({ className = '', style }: { className?: string; style?: CSSProperties }) {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className={className} style={style}>
      <path d="M10 0 C10.8 6 14 9.2 20 10 C14 10.8 10.8 14 10 20 C9.2 14 6 10.8 0 10 C6 9.2 9.2 6 10 0Z" fill="currentColor" />
    </svg>
  )
}

/** Notebook-style section divider: a thin vine with a leaf at the centre. */
export function VineDivider({ className = '' }: { className?: string }) {
  return (
    <div className={`flex items-center gap-3 ${className}`} aria-hidden="true">
      <span className="h-px flex-1 bg-gradient-to-r from-transparent to-sand" />
      <svg viewBox="0 0 60 16" className="h-4 w-14">
        <path d="M2 8 C14 2 22 14 30 8 C38 2 46 14 58 8" stroke="#B69A81" strokeWidth="1" {...stroke} />
        <path d="M30 8 C26 3 27 0 30 -1 C33 0 34 3 30 8Z" transform="translate(0 3)" fill="#928238" />
      </svg>
      <span className="h-px flex-1 bg-gradient-to-l from-transparent to-sand" />
    </div>
  )
}

/** Pressed flower for empty states. */
export function PressedFlower(p: P) {
  const { animate: _a, ...rest } = p
  void _a
  return (
    <svg viewBox="0 0 120 120" aria-hidden="true" {...rest}>
      <rect x="14" y="10" width="92" height="100" rx="2" fill="#FDFAF3" stroke="#D4BDA7" />
      <path d="M30 22 L42 18 M78 18 L90 22" stroke="#D5A18A" strokeWidth="5" opacity=".5" strokeLinecap="round" />
      <path d="M60 98 C60 80 58 66 62 48" stroke="#4F4824" strokeWidth="1.2" {...stroke} />
      <path d="M60 80 C50 78 44 70 44 62 C52 64 58 70 60 80Z" fill="#928238" opacity=".75" />
      <path d="M61 70 C70 68 76 60 76 52 C68 54 62 60 61 70Z" fill="#6A6D51" opacity=".75" />
      <g transform="translate(62 42)">
        {[0, 72, 144, 216, 288].map((r) => (
          <ellipse key={r} cx="0" cy="-8" rx="5" ry="8" fill="#D5A18A" opacity=".85" transform={`rotate(${r})`} />
        ))}
        <circle r="3.5" fill="#AA5C56" />
      </g>
    </svg>
  )
}

/** Little magnifier-over-leaf mark used for the research loading state. */
export function SeedPacket(p: P) {
  const { animate: _a, ...rest } = p
  void _a
  return (
    <svg viewBox="0 0 100 120" aria-hidden="true" {...rest}>
      <path d="M14 20 H86 V110 H14Z" fill="#F5EEE0" stroke="#B69A81" />
      <path d="M14 20 L24 8 H76 L86 20" fill="#D4BDA7" stroke="#B69A81" />
      <g style={{ transformOrigin: '50px 92px', animation: 'sway 3.2s ease-in-out infinite' }}>
        <path d="M50 92 C50 78 49 66 52 54" stroke="#4F4824" strokeWidth="1.3" {...stroke} />
        <path d="M50.5 76 C42 74 38 67 38 60 C45 62 49.5 68 50.5 76Z" fill="#928238" />
        <path d="M51 66 C58 64 62 58 62 51 C55 53 51.5 58 51 66Z" fill="#6A6D51" />
        <circle cx="52.5" cy="50" r="4.2" fill="#D5A18A" />
      </g>
      <text x="50" y="104" textAnchor="middle" fontFamily="Caveat, cursive" fontSize="10" fill="#653B42">ideas, sown</text>
    </svg>
  )
}
