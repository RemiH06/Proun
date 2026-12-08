import { useEffect, useEffectEvent, useRef, useState } from 'react'
import {
  borrarArchivo,
  fetchCuota,
  FORMATOS_SUBIDA,
  listAlbumes,
  listSources,
  listUsedSources,
  MAX_BYTES_SUBIDA,
  slug,
  subirImagen,
  thumbnailUrl,
  type Albumes,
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
const TODAS = 'imagenes'
const WALLPAPERS = 'wallpapers'

function megas(bytes: number): string {
  const mb = bytes / 1024 / 1024
  // Con un decimal abajo de 10 MB: si no, unas cuantas fotos chicas dirían "0 MB".
  return `${mb < 10 ? mb.toFixed(1) : Math.round(mb)} MB`
}

// El álbum al que va lo que se suba estando en esta carpeta ('' = sin álbum).
function albumDe(carpeta: string): string {
  return carpeta.startsWith(`${TODAS}/`) ? carpeta.slice(TODAS.length + 1) : ''
}

export function SourceFolderPicker({ value, onChange, selectedPaths, onToggle }: Props) {
  const [carpeta, setCarpeta] = useState(value || TODAS)
  const [images, setImages] = useState<SourceImage[]>([])
  const [listado, setListado] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [ocultarUsadas, setOcultarUsadas] = useState(false)
  const [usadas, setUsadas] = useState<Set<string>>(new Set())
  const [cuota, setCuota] = useState<Cuota | null>(null)
  const [albumes, setAlbumes] = useState<Albumes | null>(null)
  // Álbumes creados aquí que todavía no tienen imágenes (en el disco aún no existen).
  const [nuevos, setNuevos] = useState<string[]>([])
  const [nombreNuevo, setNombreNuevo] = useState<string | null>(null)
  const [subida, setSubida] = useState<{ hechas: number; total: number } | null>(null)
  const [fallidas, setFallidas] = useState<string[]>([])
  const [encima, setEncima] = useState(false)
  const selector = useRef<HTMLInputElement>(null)

  // Todo el estado cambia dentro de los callbacks de las promesas, nunca
  // antes (por eso el error se limpia al llegar la respuesta): así se puede
  // llamar desde el efecto de montaje sin disparar un render en cascada.
  function buscar(ruta = carpeta): Promise<void> {
    // Álbumes y cuota son extras: si fallan, el selector sigue sirviendo.
    listAlbumes().then(setAlbumes, () => setAlbumes(null))
    fetchCuota().then(setCuota, () => setCuota(null))
    return Promise.all([listSources(ruta), listUsedSources()]).then(
      ([resultado, usadas]) => {
        setError(null)
        onChange(ruta)
        setCarpeta(ruta)
        // Un álbum recién creado vive aquí solo mientras se está adentro: al
        // salir sin subirle nada desaparece, como en el disco.
        setNuevos((antes) => antes.filter((n) => `${TODAS}/${n}` === ruta))
        setImages(resultado.images)
        setListado(true)
        setUsadas(usadas)
      },
      (e: unknown) => {
        setError(e instanceof Error ? e.message : 'no se pudo leer la carpeta')
        setImages([])
      },
    )
  }

  // Al abrir el editor ya se ve lo que el usuario subió antes.
  const alMontar = useEffectEvent(() => {
    buscar()
  })
  useEffect(() => {
    alMontar()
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
    // Estando en "wallpapers" no tiene sentido subir ahí: va a las imágenes sueltas.
    const album = albumDe(carpeta)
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
          await subirImagen(archivo, album)
        } catch (e) {
          errores.push(`${archivo.name}: ${e instanceof Error ? e.message : 'no se pudo subir'}`)
        }
        setSubida({ hechas: ++hechas, total: pendientes.length })
      }
    }
    await Promise.all(Array.from({ length: Math.min(EN_PARALELO, pendientes.length) }, trabajador))
    setSubida(null)
    setFallidas(errores)
    await buscar(carpeta === WALLPAPERS ? TODAS : carpeta)
  }

  function soltar(e: React.DragEvent) {
    e.preventDefault()
    setEncima(false)
    subir(Array.from(e.dataTransfer.files))
  }

  function crearAlbum() {
    const nombre = slug(nombreNuevo ?? '')
    setNombreNuevo(null)
    if (!nombre) return
    if (!nuevos.includes(nombre)) setNuevos([...nuevos, nombre])
    buscar(`${TODAS}/${nombre}`)
  }

  async function borrar(img: SourceImage) {
    const donde = carpeta === WALLPAPERS ? 'wallpapers' : 'imagenes'
    const aviso = usadas.has(img.path)
      ? ' La usa algún wallpaper tuyo: el wallpaper no cambia, pero su JSON ya no se podrá reimportar completo.'
      : ''
    if (!window.confirm(`¿Borrar ${img.name}? No se puede deshacer.${aviso}`)) return
    try {
      await borrarArchivo(donde, img.path)
      // Si estaba en el collage, sale de ahí también: si no, la vista previa fallaría.
      if (selectedPaths.has(img.path)) onToggle(img.path, img.name)
      setFallidas([])
    } catch (e) {
      setFallidas([`${img.name}: ${e instanceof Error ? e.message : 'no se pudo borrar'}`])
    }
    await buscar()
  }

  const enDisco = albumes?.albumes.map((a) => a.nombre) ?? []
  const listaAlbumes = [...enDisco, ...nuevos.filter((n) => !enDisco.includes(n))].sort()
  const cuantas = (nombre: string) => albumes?.albumes.find((a) => a.nombre === nombre)?.imagenes ?? 0
  const album = albumDe(carpeta)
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
          o suéltalas aquí{album ? <>, van al álbum <strong>{album}</strong></> : ''}. JPEG, PNG o
          WebP, hasta {megas(MAX_BYTES_SUBIDA)} cada una; se guardan sin metadatos (ni ubicación ni
          datos de la cámara).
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
      <div className="button-row wrap albumes" role="group" aria-label="álbumes">
        <button
          type="button"
          className={carpeta === TODAS ? 'active' : ''}
          aria-pressed={carpeta === TODAS}
          onClick={() => buscar(TODAS)}
        >
          todas
        </button>
        {listaAlbumes.map((nombre) => {
          const ruta = `${TODAS}/${nombre}`
          return (
            <button
              key={nombre}
              type="button"
              className={carpeta === ruta ? 'active' : ''}
              aria-pressed={carpeta === ruta}
              onClick={() => buscar(ruta)}
            >
              {nombre} <span className="muted">{cuantas(nombre)}</span>
            </button>
          )
        })}
        <button
          type="button"
          className={carpeta === WALLPAPERS ? 'active' : ''}
          aria-pressed={carpeta === WALLPAPERS}
          onClick={() => buscar(WALLPAPERS)}
        >
          wallpapers
        </button>
        {nombreNuevo === null ? (
          <button type="button" onClick={() => setNombreNuevo('')}>
            + álbum
          </button>
        ) : (
          <form
            className="row"
            onSubmit={(e) => {
              e.preventDefault()
              crearAlbum()
            }}
          >
            <input
              type="text"
              value={nombreNuevo}
              onChange={(e) => setNombreNuevo(e.target.value)}
              onKeyDown={(e) => e.key === 'Escape' && setNombreNuevo(null)}
              placeholder="nombre del álbum"
              aria-label="nombre del álbum nuevo"
              maxLength={60}
              autoFocus
            />
            <button type="submit">crear</button>
          </form>
        )}
      </div>
      <p className="muted">
        Haz clic en una miniatura para agregarla o quitarla del collage; × la borra.
      </p>
      {error && <p className="error">{error}</p>}
      {listado && images.length === 0 && !error && (
        <p className="muted">
          {album ? 'álbum vacío: lo que subas ahora entra aquí' : 'todavía no hay imágenes aquí'}
        </p>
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
              <div key={img.path} className="celda">
                <button
                  type="button"
                  className={`thumb ${selectedPaths.has(img.path) ? 'selected' : ''}`}
                  onClick={() => onToggle(img.path, img.name)}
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
        </>
      )}
    </Seccion>
  )
}
