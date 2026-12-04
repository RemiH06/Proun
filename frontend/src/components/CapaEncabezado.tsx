import { thumbnailUrl, type LayerConfig } from '../api/client'
import { SHAPE_LABELS } from './etiquetas'

// Miniatura y nombre de una capa: encabezado de su panel y fila de la pila.
export function CapaEncabezado({ capa: c }: { capa: LayerConfig }) {
  if (c.kind === 'image') {
    return (
      <>
        <img className="image-panel-thumb" src={thumbnailUrl(c.path, 64)} alt={c.name} />
        <span className="image-panel-name" title={c.name}>
          {c.name}
        </span>
      </>
    )
  }
  if (c.kind === 'shape') {
    return (
      <>
        <span className={`shape-swatch shape-swatch-${c.shapeKind}`} />
        <span className="image-panel-name">{SHAPE_LABELS[c.shapeKind]}</span>
      </>
    )
  }
  return (
    <span className="image-panel-name" title={c.text}>
      {c.text.trim() || 'texto vacío'}
    </span>
  )
}
