import type { ShapeKind } from '../api/client'
import { Seccion } from './Seccion'

type Props = {
  onAddShape: (kind: ShapeKind) => void
  onAddText: () => void
}

const SHAPES: Array<{ label: string; kind: ShapeKind }> = [
  { label: 'rectángulo', kind: 'rect' },
  { label: 'círculo', kind: 'circle' },
  { label: 'triángulo', kind: 'triangle' },
  { label: 'rombo', kind: 'diamond' },
  { label: 'polígono', kind: 'polygon' },
  { label: 'isométrica', kind: 'iso' },
]

export function AddLayerButtons({ onAddShape, onAddText }: Props) {
  return (
    <Seccion titulo="Agregar capa">
      <div className="control-group">
        <span className="control-label">Figura</span>
        <div className="button-row wrap">
          {SHAPES.map(({ label, kind }) => (
            <button key={kind} type="button" onClick={() => onAddShape(kind)}>
              {label}
            </button>
          ))}
        </div>
      </div>
      <div className="control-group">
        <button type="button" onClick={onAddText}>
          + texto
        </button>
      </div>
    </Seccion>
  )
}
