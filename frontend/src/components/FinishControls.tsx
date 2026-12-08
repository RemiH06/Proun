import { ASCII_CHARS, type FinishConfig, type HalftoneShape, type KernelName } from '../api/client'

type Props = {
  finish: FinishConfig
  onUpdate: (patch: Partial<FinishConfig>) => void
}

const FORMAS: Array<{ value: HalftoneShape; label: string }> = [
  { value: 'circle', label: 'círculo' },
  { value: 'square', label: 'cuadro' },
  { value: 'diamond', label: 'rombo' },
  { value: 'line', label: 'línea' },
]

const KERNELS: Array<{ value: KernelName; label: string }> = [
  { value: 'sharpen', label: 'enfocar' },
  { value: 'emboss', label: 'relieve' },
  { value: 'outline', label: 'contorno' },
]

// Los efectos de "acabado" que no son manchas (esas ya tienen su
// propio control: global en `background`/`finish.stain`, o por capa en
// `stain`). Un solo componente para que el panel global (`CanvasControls`)
// y el de cada capa (`LayerConfigPanel`) no dupliquen estos sliders.
export function FinishControls({ finish, onUpdate }: Props) {
  return (
    <>
      <div className="control-group">
        <span className="control-label">Viñeta</span>
        <input
          type="range"
          min={0}
          max={1}
          step={0.05}
          value={finish.vignette}
          onChange={(e) => onUpdate({ vignette: Number(e.target.value) })}
        />
      </div>

      <div className="control-group">
        <span className="control-label">Grano</span>
        <input
          type="range"
          min={0}
          max={1}
          step={0.05}
          value={finish.grain}
          onChange={(e) => onUpdate({ grain: Number(e.target.value) })}
        />
      </div>

      <div className="control-group">
        <span className="control-label">Desenfoque</span>
        <input
          type="range"
          min={0}
          max={20}
          step={0.5}
          value={finish.blur}
          onChange={(e) => onUpdate({ blur: Number(e.target.value) })}
        />
      </div>

      <div className="control-group">
        <span className="control-label">Contraste</span>
        <input
          type="range"
          min={0.5}
          max={2}
          step={0.05}
          value={finish.contrast}
          onChange={(e) => onUpdate({ contrast: Number(e.target.value) })}
        />
      </div>

      <div className="control-group">
        <span className="control-label">Brillo</span>
        <input
          type="range"
          min={0.5}
          max={2}
          step={0.05}
          value={finish.brightness}
          onChange={(e) => onUpdate({ brightness: Number(e.target.value) })}
        />
      </div>

      <div className="control-group">
        <span className="control-label">Saturación</span>
        <input
          type="range"
          min={0.5}
          max={2}
          step={0.05}
          value={finish.saturation}
          onChange={(e) => onUpdate({ saturation: Number(e.target.value) })}
        />
      </div>

      <div className="control-group">
        <span className="control-label">Veladura</span>
        <div className="button-row">
          <button
            type="button"
            className={finish.overlay.on ? 'active' : ''}
            onClick={() => onUpdate({ overlay: { ...finish.overlay, on: !finish.overlay.on } })}
          >
            {finish.overlay.on ? 'activa' : 'apagada'}
          </button>
        </div>
        {finish.overlay.on && (
          <div className="sub-controls">
            <input
              type="color"
              value={finish.overlay.color}
              onChange={(e) => onUpdate({ overlay: { ...finish.overlay, color: e.target.value } })}
            />
            <span className="control-label">opacidad</span>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={finish.overlay.opacity}
              onChange={(e) =>
                onUpdate({ overlay: { ...finish.overlay, opacity: Number(e.target.value) } })
              }
            />
          </div>
        )}
      </div>

      <div className="control-group">
        <span className="control-label">Desfase de canales</span>
        <input
          type="range"
          min={0}
          max={0.02}
          step={0.001}
          value={finish.shift}
          onChange={(e) => onUpdate({ shift: Number(e.target.value) })}
        />
        {finish.shift > 0 && (
          <div className="sub-controls">
            <span className="control-label">ángulo</span>
            <input
              type="range"
              min={0}
              max={180}
              step={15}
              value={finish.shiftAngle}
              onChange={(e) => onUpdate({ shiftAngle: Number(e.target.value) })}
            />
          </div>
        )}
      </div>

      <div className="control-group">
        <span className="control-label">Tilt-shift</span>
        <div className="button-row">
          <button
            type="button"
            className={finish.tiltShift.on ? 'active' : ''}
            onClick={() => onUpdate({ tiltShift: { ...finish.tiltShift, on: !finish.tiltShift.on } })}
          >
            {finish.tiltShift.on ? 'activo' : 'apagado'}
          </button>
        </div>
        {finish.tiltShift.on && (
          <div className="sub-controls">
            <span className="control-label">foco</span>
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={finish.tiltShift.focus}
              onChange={(e) =>
                onUpdate({ tiltShift: { ...finish.tiltShift, focus: Number(e.target.value) } })
              }
            />
            <span className="control-label">franja nítida</span>
            <input
              type="range"
              min={0}
              max={0.8}
              step={0.05}
              value={finish.tiltShift.band}
              onChange={(e) =>
                onUpdate({ tiltShift: { ...finish.tiltShift, band: Number(e.target.value) } })
              }
            />
            <span className="control-label">desenfoque</span>
            <input
              type="range"
              min={0.002}
              max={0.03}
              step={0.002}
              value={finish.tiltShift.blur}
              onChange={(e) =>
                onUpdate({ tiltShift: { ...finish.tiltShift, blur: Number(e.target.value) } })
              }
            />
          </div>
        )}
      </div>

      <div className="control-group">
        <span className="control-label">Mediana</span>
        <div className="button-row">
          {([0, 3, 5, 7] as const).map((n) => (
            <button
              key={n}
              type="button"
              className={finish.median === n ? 'active' : ''}
              onClick={() => onUpdate({ median: n })}
            >
              {n === 0 ? 'no' : `${n}x${n}`}
            </button>
          ))}
        </div>
      </div>

      <div className="control-group">
        <span className="control-label">Kuwahara (pintado)</span>
        <input
          type="range"
          min={0}
          max={0.02}
          step={0.001}
          value={finish.kuwahara}
          aria-valuetext={finish.kuwahara === 0 ? 'apagado' : `radio ${finish.kuwahara}`}
          onChange={(e) => onUpdate({ kuwahara: Number(e.target.value) })}
        />
      </div>

      <div className="control-group">
        <span className="control-label">Convolución</span>
        <div className="button-row">
          <button
            type="button"
            className={!finish.kernel.on ? 'active' : ''}
            onClick={() => onUpdate({ kernel: { ...finish.kernel, on: false } })}
          >
            no
          </button>
          {KERNELS.map((k) => (
            <button
              key={k.value}
              type="button"
              className={finish.kernel.on && !finish.kernel.matrix && finish.kernel.name === k.value ? 'active' : ''}
              onClick={() =>
                onUpdate({ kernel: { ...finish.kernel, on: true, name: k.value, matrix: null, scale: null, offset: 0 } })
              }
            >
              {k.label}
            </button>
          ))}
          {finish.kernel.matrix && (
            <button type="button" className={finish.kernel.on ? 'active' : ''}
              onClick={() => onUpdate({ kernel: { ...finish.kernel, on: true } })}>
              propia
            </button>
          )}
        </div>
        {finish.kernel.on && (
          <input
            type="range"
            min={0}
            max={1}
            step={0.05}
            value={finish.kernel.amount}
            aria-label="intensidad de la convolución"
            onChange={(e) => onUpdate({ kernel: { ...finish.kernel, amount: Number(e.target.value) } })}
          />
        )}
      </div>

      <div className="control-group">
        <span className="control-label">Bordes</span>
        <input
          type="range"
          min={0}
          max={1}
          step={0.05}
          value={finish.edges}
          onChange={(e) => onUpdate({ edges: Number(e.target.value) })}
        />
      </div>

      <div className="control-group">
        <span className="control-label">Tramado</span>
        <div className="button-row">
          <button
            type="button"
            className={finish.dither.on ? 'active' : ''}
            onClick={() => onUpdate({ dither: { ...finish.dither, on: !finish.dither.on } })}
          >
            {finish.dither.on ? 'activo' : 'apagado'}
          </button>
          {finish.dither.on && (
            <button
              type="button"
              className={finish.dither.color ? 'active' : ''}
              onClick={() =>
                onUpdate({
                  dither: {
                    ...finish.dither,
                    color: !finish.dither.color,
                    // En color el motor acepta hasta 6 niveles por canal.
                    levels: Math.min(finish.dither.levels, 6),
                  },
                })
              }
            >
              {finish.dither.color ? 'a color' : 'en grises'}
            </button>
          )}
        </div>
        {finish.dither.on && (
          <div className="sub-controls">
            <div className="button-row">
              {(['floyd', 'bayer'] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  className={finish.dither.mode === m ? 'active' : ''}
                  onClick={() => onUpdate({ dither: { ...finish.dither, mode: m } })}
                  title={m === 'floyd' ? 'difunde el error: grano orgánico' : 'matriz ordenada de 8x8'}
                >
                  {m === 'floyd' ? 'difuso' : 'ordenado'}
                </button>
              ))}
            </div>
            <span className="control-label">niveles: {finish.dither.levels}</span>
            <input
              type="range"
              min={2}
              max={finish.dither.color ? 6 : 16}
              step={1}
              value={finish.dither.levels}
              onChange={(e) => onUpdate({ dither: { ...finish.dither, levels: Number(e.target.value) } })}
            />
          </div>
        )}
      </div>

      <div className="control-group">
        <span className="control-label">Semitono</span>
        <div className="button-row">
          {(['off', 'gray', 'cmyk'] as const).map((m) => {
            const activo = m === 'off' ? !finish.halftone.on : finish.halftone.on && finish.halftone.mode === m
            return (
              <button
                key={m}
                type="button"
                className={activo ? 'active' : ''}
                onClick={() =>
                  onUpdate({
                    halftone:
                      m === 'off'
                        ? { ...finish.halftone, on: false }
                        : { ...finish.halftone, on: true, mode: m, angle: m === 'cmyk' ? 0 : 45 },
                  })
                }
              >
                {m === 'off' ? 'no' : m === 'gray' ? 'una tinta' : 'cmyk'}
              </button>
            )
          })}
        </div>
        {finish.halftone.on && (
          <div className="sub-controls">
            <span className="control-label">punto</span>
            <div className="button-row">
              {FORMAS.map((f) => (
                <button
                  key={f.value}
                  type="button"
                  className={finish.halftone.shape === f.value ? 'active' : ''}
                  onClick={() => onUpdate({ halftone: { ...finish.halftone, shape: f.value } })}
                >
                  {f.label}
                </button>
              ))}
            </div>
            <span className="control-label">celda</span>
            <input
              type="range"
              min={0.002}
              max={0.05}
              step={0.001}
              value={finish.halftone.cell}
              onChange={(e) => onUpdate({ halftone: { ...finish.halftone, cell: Number(e.target.value) } })}
            />
            <span className="control-label">ángulo: {finish.halftone.angle}°</span>
            <input
              type="range"
              min={0}
              max={90}
              step={5}
              value={finish.halftone.angle}
              onChange={(e) => onUpdate({ halftone: { ...finish.halftone, angle: Number(e.target.value) } })}
            />
            {finish.halftone.mode === 'gray' && (
              <>
                <span className="control-label">tinta y papel</span>
                <div className="button-row">
                  <input
                    type="color"
                    aria-label="color de la tinta"
                    value={finish.halftone.ink}
                    onChange={(e) => onUpdate({ halftone: { ...finish.halftone, ink: e.target.value } })}
                  />
                  <input
                    type="color"
                    aria-label="color del papel"
                    value={finish.halftone.paper}
                    onChange={(e) => onUpdate({ halftone: { ...finish.halftone, paper: e.target.value } })}
                  />
                </div>
              </>
            )}
          </div>
        )}
      </div>

      <div className="control-group">
        <span className="control-label">Texto (ascii)</span>
        <div className="button-row">
          <button
            type="button"
            className={finish.ascii.on ? 'active' : ''}
            onClick={() => onUpdate({ ascii: { ...finish.ascii, on: !finish.ascii.on } })}
          >
            {finish.ascii.on ? 'activo' : 'apagado'}
          </button>
          {finish.ascii.on && (
            <button
              type="button"
              className={finish.ascii.color ? 'active' : ''}
              onClick={() => onUpdate({ ascii: { ...finish.ascii, color: !finish.ascii.color } })}
            >
              {finish.ascii.color ? 'a color' : 'una tinta'}
            </button>
          )}
        </div>
        {finish.ascii.on && (
          <div className="sub-controls">
            <span className="control-label">celda</span>
            <input
              type="range"
              min={0.004}
              max={0.05}
              step={0.001}
              value={finish.ascii.cell}
              onChange={(e) => onUpdate({ ascii: { ...finish.ascii, cell: Number(e.target.value) } })}
            />
            <span className="control-label">caracteres, de claro a denso</span>
            <input
              type="text"
              maxLength={64}
              value={finish.ascii.chars}
              aria-label="caracteres del más claro al más denso"
              onChange={(e) => onUpdate({ ascii: { ...finish.ascii, chars: e.target.value } })}
              onBlur={() => {
                // El motor pide al menos dos caracteres: vacío vuelve al juego de siempre.
                if (finish.ascii.chars.length < 2) onUpdate({ ascii: { ...finish.ascii, chars: ASCII_CHARS } })
              }}
            />
            <span className="control-label">{finish.ascii.color ? 'papel' : 'tinta y papel'}</span>
            <div className="button-row">
              {!finish.ascii.color && (
                <input
                  type="color"
                  aria-label="color de las letras"
                  value={finish.ascii.ink}
                  onChange={(e) => onUpdate({ ascii: { ...finish.ascii, ink: e.target.value } })}
                />
              )}
              <input
                type="color"
                aria-label="color del papel"
                value={finish.ascii.paper}
                onChange={(e) => onUpdate({ ascii: { ...finish.ascii, paper: e.target.value } })}
              />
            </div>
          </div>
        )}
      </div>
    </>
  )
}
