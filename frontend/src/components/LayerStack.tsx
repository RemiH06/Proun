import { useState } from 'react'
import type { LayerConfig, Options } from '../api/client'
import { CapaEncabezado } from './CapaEncabezado'
import { LayerConfigPanel } from './LayerConfigPanel'

type Props = {
  layers: LayerConfig[]
  options: Options | null
  selectedId: string | null
  onSelect: (id: string) => void
  onUpdate: (id: string, patch: Partial<LayerConfig>) => void
  onMove: (id: string, destino: number) => void
  onRemove: (id: string) => void
  onDuplicate: (id: string) => void
}

// Pila de capas como en los programas de dibujo: la de arriba de la lista
// es la que queda adelante. Cada fila tiene su ojo y se arrastra para
// cambiar el orden; abajo van los ajustes de la capa elegida. Arrastrar es
// solo con mouse (HTML drag and drop), así que los botones subir/bajar
// hacen lo mismo con teclado.
export function LayerStack({
  layers,
  options,
  selectedId,
  onSelect,
  onUpdate,
  onMove,
  onRemove,
  onDuplicate,
}: Props) {
  const [arrastrada, setArrastrada] = useState<string | null>(null)
  const [destino, setDestino] = useState<string | null>(null)

  if (layers.length === 0) {
    return <p className="muted">elige miniaturas o agrega una figura o un texto: cada uno entra como una capa</p>
  }

  const indiceElegida = layers.findIndex((capa) => capa.id === selectedId)
  const elegida = indiceElegida === -1 ? null : layers[indiceElegida]
  // De adelante hacia atrás, como se lee una pila.
  const pila = layers.map((capa, indice) => ({ capa, indice })).reverse()

  function soltar(indice: number) {
    if (arrastrada) onMove(arrastrada, indice)
    setArrastrada(null)
    setDestino(null)
  }

  return (
    <>
      <ol className="capas" aria-label="capas, de adelante hacia atrás">
        {pila.map(({ capa, indice }) => (
          <li
            key={capa.id}
            className={[
              'capa',
              capa.id === selectedId ? 'elegida' : '',
              capa.id === destino && arrastrada !== capa.id ? 'destino' : '',
              capa.visible ? '' : 'oculta',
            ].join(' ')}
            draggable
            onDragStart={(e) => {
              e.dataTransfer.effectAllowed = 'move'
              // Firefox no empieza a arrastrar sin algún dato.
              e.dataTransfer.setData('text/plain', capa.id)
              setArrastrada(capa.id)
            }}
            onDragOver={(e) => {
              e.preventDefault()
              setDestino(capa.id)
            }}
            onDragLeave={() => setDestino((d) => (d === capa.id ? null : d))}
            onDrop={(e) => {
              e.preventDefault()
              soltar(indice)
            }}
            onDragEnd={() => {
              setArrastrada(null)
              setDestino(null)
            }}
          >
            <button
              type="button"
              className="capa-ojo"
              aria-pressed={capa.visible}
              title={capa.visible ? 'ocultar' : 'mostrar'}
              onClick={() => onUpdate(capa.id, { visible: !capa.visible })}
            >
              {capa.visible ? '●' : '○'}
            </button>
            <button
              type="button"
              className="capa-nombre"
              aria-current={capa.id === selectedId}
              onClick={() => onSelect(capa.id)}
            >
              <CapaEncabezado capa={capa} />
            </button>
          </li>
        ))}
      </ol>
      {elegida && (
        <>
          <div className="button-row capas-acciones">
            <button
              type="button"
              disabled={indiceElegida === layers.length - 1}
              onClick={() => onMove(elegida.id, indiceElegida + 1)}
            >
              subir
            </button>
            <button type="button" disabled={indiceElegida === 0} onClick={() => onMove(elegida.id, indiceElegida - 1)}>
              bajar
            </button>
          </div>
          <LayerConfigPanel
            key={elegida.id}
            config={elegida}
            options={options}
            onUpdate={(patch) => onUpdate(elegida.id, patch)}
            onRemove={() => onRemove(elegida.id)}
            onDuplicate={() => onDuplicate(elegida.id)}
          />
        </>
      )}
    </>
  )
}
