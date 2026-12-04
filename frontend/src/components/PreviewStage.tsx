import { useRef, useState } from 'react'
import type { Caja, LayerConfig } from '../api/client'

type Punto = { x: number; y: number }

type Props = {
  imageUrl: string | null
  loading: boolean
  error: string | null
  // Ancho entre alto del lienzo, para que el escenario tenga su forma
  // antes de que llegue la primera imagen.
  aspecto: number
  cajas: Caja[]
  layers: LayerConfig[]
  selectedId: string | null
  onSelect: (id: string) => void
  onMove: (id: string, posicion: Punto) => void
}

// `activo` en falso = ya se soltó; `cajas` son las que había al soltar,
// para saber cuándo llegaron las nuevas.
type Arrastre = {
  id: string
  inicio: Punto
  centro: Punto
  delta: Punto
  w: number
  h: number
  activo: boolean
  cajas: Caja[]
}

const recortar = (v: number) => Math.min(1, Math.max(0, v))

// Vista previa del editor: clic sobre la imagen elige la capa de más
// arriba bajo el puntero (las cajas vienen de la API) y arrastrar la mueve.
// La imagen no se mueve en vivo: el motor la vuelve a pintar al soltar (o
// mientras, con el debounce). Lo que sigue al puntero es el recuadro.
export function PreviewStage({
  imageUrl,
  loading,
  error,
  aspecto,
  cajas,
  layers,
  selectedId,
  onSelect,
  onMove,
}: Props) {
  const ref = useRef<HTMLDivElement>(null)
  const [arrastre, setArrastre] = useState<Arrastre | null>(null)
  const [sobreCapa, setSobreCapa] = useState(false)

  const visibles = new Set(layers.filter((capa) => capa.visible).map((capa) => capa.id))

  function punto(e: React.PointerEvent): Punto | null {
    const rect = ref.current?.getBoundingClientRect()
    if (!rect || rect.width === 0) return null
    return { x: (e.clientX - rect.left) / rect.width, y: (e.clientY - rect.top) / rect.height }
  }

  function capaEn(p: Punto): Caja | undefined {
    // Orden de pintado: la última queda encima, así que se busca de atrás.
    for (let i = cajas.length - 1; i >= 0; i--) {
      const c = cajas[i]
      if (visibles.has(c.id) && p.x >= c.x && p.x <= c.x + c.w && p.y >= c.y && p.y <= c.y + c.h) return c
    }
    return undefined
  }

  function onPointerDown(e: React.PointerEvent<HTMLDivElement>) {
    if (e.button !== 0) return
    const p = punto(e)
    const caja = p && capaEn(p)
    if (!p || !caja) return
    onSelect(caja.id)
    e.currentTarget.setPointerCapture(e.pointerId)
    const centro = { x: caja.x + caja.w / 2, y: caja.y + caja.h / 2 }
    setArrastre({ id: caja.id, inicio: p, centro, delta: { x: 0, y: 0 }, w: caja.w, h: caja.h, activo: true, cajas })
  }

  function onPointerMove(e: React.PointerEvent<HTMLDivElement>) {
    const p = punto(e)
    if (!p) return
    if (!arrastre?.activo) {
      setSobreCapa(Boolean(capaEn(p)))
      return
    }
    // El centro no sale del lienzo; el recuadro sigue al centro ya recortado.
    const centro = {
      x: recortar(arrastre.centro.x + p.x - arrastre.inicio.x),
      y: recortar(arrastre.centro.y + p.y - arrastre.inicio.y),
    }
    setArrastre({ ...arrastre, delta: { x: centro.x - arrastre.centro.x, y: centro.y - arrastre.centro.y } })
    onMove(arrastre.id, centro)
  }

  function onPointerUp() {
    setArrastre((a) => (a ? { ...a, activo: false, cajas } : null))
  }

  // Mientras dura el arrastre, y después hasta que llegan las cajas nuevas,
  // el recuadro sale del propio arrastre y no de las cajas: así no brinca de
  // vuelta mientras el motor pinta, y una vista previa que llega a medio
  // camino (ya con la capa corrida) no lo mueve dos veces.
  const siguiendo = arrastre && arrastre.id === selectedId && (arrastre.activo || arrastre.cajas === cajas)
  const marco =
    arrastre && siguiendo
      ? {
          x: arrastre.centro.x + arrastre.delta.x - arrastre.w / 2,
          y: arrastre.centro.y + arrastre.delta.y - arrastre.h / 2,
          w: arrastre.w,
          h: arrastre.h,
        }
      : cajas.find((c) => c.id === selectedId && visibles.has(c.id))

  return (
    <section className="preview" aria-label="vista previa">
      <div className="preview-frame">
        <div
          ref={ref}
          className={`stage ${arrastre?.activo ? 'arrastrando' : sobreCapa ? 'sobre-capa' : ''}`}
          style={{ '--aspecto': aspecto } as React.CSSProperties}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={onPointerUp}
          onPointerLeave={() => setSobreCapa(false)}
        >
          {imageUrl ? (
            <img src={imageUrl} alt="vista previa del collage" draggable={false} />
          ) : (
            !loading && !error && <p className="muted stage-vacio">elige una carpeta con imágenes para empezar</p>
          )}
          {marco && (
            <div
              className="stage-caja"
              style={{
                left: `${marco.x * 100}%`,
                top: `${marco.y * 100}%`,
                width: `${marco.w * 100}%`,
                height: `${marco.h * 100}%`,
              }}
            />
          )}
          {loading && <span className="stage-estado">generando...</span>}
        </div>
      </div>
      {error && <p className="error">{error}</p>}
      {imageUrl && <p className="muted">clic en una imagen para elegir su capa, arrástrala para moverla</p>}
    </section>
  )
}
