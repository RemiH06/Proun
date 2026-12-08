import { useEffect, useRef, useState } from 'react'
import {
  fetchCuota,
  FORMATOS_SUBIDA,
  listSources,
  listUsedSources,
  MAX_BYTES_SUBIDA,
  subirImagen,
  thumbnailUrl,
  type Cuota,
  type SourceImage,
} from '../api/client'
import { Seccion } from './Seccion'

type Props = {
  value: string
  onChange: (path: string) => void
  selectedPaths: Set<string>
  onToggle: (path: string, name: string) => void
}

// Subidas a la vez: el servidor recodifica cada una y comparte CPU con los renders.
const EN_PARALELO = 3

function megas(bytes: number): string {
  const mb = bytes / 1024 / 1024
  // Con un decimal abajo de 10 MB: si no, unas cuantas fotos chicas dirían "0 MB".
  return `${mb < 10 ? mb.toFixed(1) : Math.round(mb)} MB`
}

export function SourceFolderPicker({ value, onChange, selectedPaths, onToggle }: Props) {
  const [draft, setDraft] = useState(value)
  const [images, setImages] = useState<SourceImage[]>([])
  const [resolvedPath, setResolvedPath] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [ocultarUsadas, setOcultarUsadas] = useState(false)
  const [usadas, setUsadas] = useState<Set<string>>(new Set())
  const [cuota, setCuota] = useState<Cuota | null>(null)
  const [subida, setSubida] = useState<{ hechas: number; total: number } | null>(null)
  const [fallidas, setFallidas] = useState<string[]>([])
  const [encima, setEncima] = useState(false)
  const selector = useRef<HTMLInputElement>(null)

  async function buscar(ruta = draft) {
    setLoading(true)
    setError(null)
    try {
      const resultado = await listSources(ruta)
      onChange(ruta)
      setDraft(ruta)
      setImages(resultado.images)
      setResolvedPath(resultado.path)
      setUsadas(await listUsedSources())
    } catch (e) {
      setError(e instanceof Error ? e.message : 'no se pudo leer la carpeta')
      setImages([])
      setResolvedPath(null)
    } finally {
      setLoading(false)
    }
    // La cuota es un extra: si falla, el selector sigue sirviendo.
    fetchCuota().then(setCuota, () => setCuota(null))
  }

  // Al abrir el editor ya se ve lo que el usuario subió antes.
  useEffect(() => {
    buscar(value)
  }, [])

  // Un archivo soltado fuera de la zona haría que el navegador lo abra y se
  // pierda el collage: fuera de la zona, soltar no hace nada.
  useEffect(() => {
    const ignorar = (e: DragEvent) => {
      if (e.dataTransfer?.types.includes('Files')) e.preventDefault()
    }
    window.addEventListener('dragover', ignorar)
    window.addEventListener('drop', ignorar)
    return () => {
      window.removeEventListener('dragover', ignorar)
      window.removeEventListener('drop', ignorar)
    }
  }, [])

  async function subir(archivos: File[]) {
    if (archivos.length === 0 || subida) return
    const errores: string[] = []
    const pendientes = archivos.filter((archivo) => {
      // Se avisa sin mandarlo: el servidor lo rechazaría igual, después de subirlo entero.
      if (archivo.size > MAX_BYTES_SUBIDA) {
        errores.push(`${archivo.name}: pasa de ${megas(MAX_BYTES_SUBIDA)}`)
        return false
      }
      return true
    })
    let hechas = 0
    setFallidas([])
    setSubida({ hechas, total: pendientes.length })
    const cola = [...pendientes]
    async function trabajador() {
      for (let archivo = cola.shift(); archivo; archivo = cola.shift()) {
        try {
          await subirImagen(archivo)
        } catch (e) {
          errores.push(`${archivo.name}: ${e instanceof Error ? e.message : 'no se pudo subir'}`)
        }
        setSubida({ hechas: ++hechas, total: pendientes.length })
      }
    }
    await Promise.all(Array.from({ length: Math.min(EN_PARALELO, pendientes.length) }, trabajador))
    setSubida(null)
    setFallidas(errores)
    await buscar('imagenes')
  }

  function soltar(e: React.DragEvent) {
    e.preventDefault()
    setEncima(false)
    subir(Array.from(e.dataTransfer.files))
  }

  const visibles = ocultarUsadas ? images.filter((img) => !usadas.has(img.path)) : images
  const ocultas = images.length - visibles.length

  return (
    <Seccion titulo="Fuentes">
      <div
        className={`zona-subida ${encima ? 'encima' : ''}`}
        onDragOver={(e) => {
          e.preventDefault()
          setEncima(true)
        }}
        onDragLeave={(e) => {
          // Solo al salir de la zona, no al pasar de un hijo a otro.
          if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setEncima(false)
        }}
        onDrop={soltar}
      >
        <button type="button" onClick={() => selector.current?.click()} disabled={subida !== null}>
          {subida ? `subiendo ${subida.hechas} de ${subida.total}...` : 'subir imágenes'}
        </button>
        <input
          ref={selector}
          type="file"
          accept={FORMATOS_SUBIDA}
          multiple
          hidden
          onChange={(e) => {
            subir(Array.from(e.target.files ?? []))
            e.target.value = ''
          }}
        />
        <p className="muted">
          o suéltalas aquí. JPEG, PNG o WebP, hasta {megas(MAX_BYTES_SUBIDA)} cada una; se guardan
          sin metadatos (ni ubicación ni datos de la cámara).
        </p>
        {cuota && (
          <p className="muted">
            usas {megas(cuota.usado)}
            {cuota.tope !== null && ` de ${megas(cuota.tope)}`}
          </p>
        )}
      </div>
      <div aria-live="polite">
        {fallidas.length > 0 && (
          <ul className="error">
            {fallidas.map((f) => (
              <li key={f}>{f}</li>
            ))}
          </ul>
        )}
      </div>
      <div className="row">
        <input
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => e.key === 'Enter' && buscar()}
          placeholder="carpeta de imágenes, ej. imagenes"
          aria-label="carpeta a buscar"
        />
        <button onClick={() => buscar()} disabled={loading}>
          {loading ? 'buscando...' : 'buscar'}
        </button>
      </div>
      <p className="muted">
        Busca en tus carpetas: <code>imagenes</code> o <code>wallpapers</code>. Haz clic en una
        miniatura para agregarla o quitarla del collage.
      </p>
      {error && <p className="error">{error}</p>}
      {resolvedPath !== null && images.length === 0 && !error && (
        <p className="muted">todavía no hay imágenes aquí</p>
      )}
      {images.length > 0 && (
        <>
          <label className="muted">
            <input
              type="checkbox"
              checked={ocultarUsadas}
              onChange={(e) => setOcultarUsadas(e.target.checked)}
            />{' '}
            ocultar las ya usadas en wallpapers
          </label>
          <p className="muted">
            {visibles.length} imágenes{ocultas > 0 ? ` (${ocultas} ocultas)` : ''},{' '}
            {selectedPaths.size} seleccionadas
          </p>
          <div className="thumbs">
            {visibles.map((img) => (
              <button
                key={img.path}
                type="button"
                className={`thumb ${selectedPaths.has(img.path) ? 'selected' : ''}`}
                onClick={() => onToggle(img.path, img.name)}
                title={img.name}
              >
                <img src={thumbnailUrl(img.path)} alt={img.name} />
              </button>
            ))}
          </div>
        </>
      )}
    </Seccion>
  )
}
