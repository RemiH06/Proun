import { useEffect, useEffectEvent, useState } from 'react'
import { borrarArchivo, listSources, thumbnailUrl, type SourceImage } from '../api/client'

type Props = {
  selected: string | null
  onSelect: (path: string | null) => void
}

// Como SourceFolderPicker, pero de selección única: acá no se arma una lista
// de capas para componer, se elige UN wallpaper ya exportado para volver a
// colorearlo. Lista la carpeta `wallpapers` del usuario entera.
export function WallpaperPicker({ selected, onSelect }: Props) {
  const [images, setImages] = useState<SourceImage[]>([])
  const [listado, setListado] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // Arranca en true: la primera búsqueda sale al montar.
  const [loading, setLoading] = useState(true)

  // Todo el estado cambia dentro de los callbacks de la promesa, nunca
  // antes: así se puede llamar desde el efecto de montaje sin disparar un
  // render en cascada. Quien la llama desde un clic prende `loading` antes
  // (`actualizar`).
  function buscar(): Promise<void> {
    return listSources('wallpapers')
      .then(
        (resultado) => {
          setImages(resultado.images)
          setListado(true)
          setError(null)
        },
        (e: unknown) => {
          setError(e instanceof Error ? e.message : 'no se pudo leer la carpeta')
          setImages([])
        },
      )
      .finally(() => setLoading(false))
  }

  function actualizar() {
    setLoading(true)
    buscar()
  }

  const alMontar = useEffectEvent(() => {
    buscar()
  })
  useEffect(() => {
    alMontar()
  }, [])

  async function borrar(img: SourceImage) {
    if (!window.confirm(`¿Borrar ${img.name}? No se puede deshacer.`)) return
    try {
      await borrarArchivo('wallpapers', img.path)
      if (selected === img.path) onSelect(null)
    } catch (e) {
      setError(`${img.name}: ${e instanceof Error ? e.message : 'no se pudo borrar'}`)
      return
    }
    await buscar()
  }

  return (
    <section className="panel">
      <h2>Wallpaper</h2>
      <div className="row">
        <p className="muted">
          Tus wallpapers exportados y sus variantes. Haz clic en uno para volver a colorearlo; ×
          lo borra (si su carpeta se queda sin imágenes, se va con su JSON).
        </p>
        <button onClick={actualizar} disabled={loading}>
          {loading ? 'buscando...' : 'actualizar'}
        </button>
      </div>
      {error && <p className="error">{error}</p>}
      {listado && images.length === 0 && !error && (
        <p className="muted">todavía no exportas ningún wallpaper</p>
      )}
      {images.length > 0 && (
        <div className="thumbs">
          {images.map((img) => (
            <div key={img.path} className="celda">
              <button
                type="button"
                className={`thumb ${selected === img.path ? 'selected' : ''}`}
                onClick={() => onSelect(img.path)}
                title={img.name}
              >
                <img src={thumbnailUrl(img.path)} alt={img.name} />
              </button>
              <button
                type="button"
                className="borrar"
                onClick={() => borrar(img)}
                aria-label={`borrar ${img.name}`}
                title={`borrar ${img.name}`}
              >
                ×
              </button>
            </div>
          ))}
        </div>
      )}
    </section>
  )
}
