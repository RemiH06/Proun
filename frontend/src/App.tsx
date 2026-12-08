import { useEffect, useRef, useState } from 'react'
import './App.css'
import { fetchOptions, preview, type Caja, type Options } from './api/client'
import { AddLayerButtons } from './components/AddLayerButtons'
import { CanvasControls } from './components/CanvasControls'
import { ExportButton } from './components/ExportButton'
import { LayerStack } from './components/LayerStack'
import { ParamControls } from './components/ParamControls'
import { PreviewStage } from './components/PreviewStage'
import { RecolorView } from './components/RecolorView'
import { SourceFolderPicker } from './components/SourceFolderPicker'
import { SpecIO } from './components/SpecIO'
import { useDebouncedValue } from './hooks/useDebouncedValue'
import { useSpecState } from './hooks/useSpecState'

type Vista = 'editor' | 'recolorear'

// Qué barra lateral quedó abierta: comodidad de quien mira, así que vive en
// localStorage, que puede no estar (ventana privada) sin que nada se rompa.
function leerAbierta(clave: string): boolean {
  try {
    return localStorage.getItem(clave) !== 'cerrada'
  } catch {
    return true
  }
}

function useBarra(clave: string) {
  const [abierta, setAbierta] = useState(() => leerAbierta(clave))
  function alternar() {
    setAbierta((a) => {
      try {
        localStorage.setItem(clave, a ? 'cerrada' : 'abierta')
      } catch {
        // sin almacenamiento, solo dura esta visita
      }
      return !a
    })
  }
  return [abierta, alternar] as const
}

function aspectoDe(resolution: string): number {
  const [ancho, alto] = resolution.split('x').map(Number)
  return ancho > 0 && alto > 0 ? ancho / alto : 16 / 9
}

export default function App() {
  const [vista, setVista] = useState<Vista>('editor')
  const {
    state,
    selectedId,
    select,
    update,
    reroll,
    toggleImage,
    addShape,
    addText,
    updateLayer,
    removeLayer,
    duplicateLayer,
    moveLayer,
    updateBackground,
    updateFinish,
    loadState,
  } = useSpecState()
  const [folderPath, setFolderPath] = useState('imagenes')
  const [options, setOptions] = useState<Options | null>(null)
  const [imageUrl, setImageUrl] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [cajas, setCajas] = useState<Caja[]>([])
  const [izqAbierta, alternarIzq] = useBarra('proun.barra.izquierda')
  const [derAbierta, alternarDer] = useBarra('proun.barra.derecha')
  const lastUrl = useRef<string | null>(null)

  useEffect(() => {
    fetchOptions()
      .then(setOptions)
      .catch(() => {
        // Sin backend todavía no hay mucho que mostrar; los controles quedan
        // con el valor actual como única opción hasta que responda.
      })
  }, [])

  const debounced = useDebouncedValue(state, 300)

  useEffect(() => {
    if (debounced.layers.length === 0) {
      setImageUrl(null)
      setCajas([])
      return
    }
    let vigente = true
    setLoading(true)
    setError(null)
    preview(debounced)
      .then(({ blob, cajas }) => {
        if (!vigente) return
        const url = URL.createObjectURL(blob)
        if (lastUrl.current) URL.revokeObjectURL(lastUrl.current)
        lastUrl.current = url
        setImageUrl(url)
        setCajas(cajas)
      })
      .catch((e) => {
        if (vigente) {
          setError(e instanceof Error ? e.message : 'no se pudo generar la vista previa')
        }
      })
      .finally(() => {
        if (vigente) setLoading(false)
      })
    return () => {
      vigente = false
    }
  }, [debounced])

  const selectedPaths = new Set(
    state.layers.filter((capa) => capa.kind === 'image').map((capa) => capa.path),
  )

  return (
    <div className="app">
      <header className="masthead">
        <img src="/favicon.svg" alt="" className="masthead-mark" />
        <h1>Proun</h1>
        <p className="muted">generador de wallpapers tipo collage</p>
        <div className="view-switch">
          <button
            type="button"
            className={vista === 'editor' ? 'active' : ''}
            onClick={() => setVista('editor')}
          >
            editor
          </button>
          <button
            type="button"
            className={vista === 'recolorear' ? 'active' : ''}
            onClick={() => setVista('recolorear')}
          >
            recolorear
          </button>
        </div>
      </header>
      {vista === 'editor' ? (
        <main className={`layout ${izqAbierta ? '' : 'izq-cerrada'} ${derAbierta ? '' : 'der-cerrada'}`}>
          <aside className="lateral" aria-label="fuentes y ajustes del lienzo">
            <button
              type="button"
              className="lateral-toggle"
              aria-expanded={izqAbierta}
              onClick={alternarIzq}
              title={izqAbierta ? 'esconder el panel' : 'mostrar el panel'}
            >
              {izqAbierta ? '‹ panel' : 'panel ›'}
            </button>
            <div className="lateral-cuerpo" hidden={!izqAbierta}>
              <SourceFolderPicker
                value={folderPath}
                onChange={setFolderPath}
                selectedPaths={selectedPaths}
                onToggle={toggleImage}
              />
              <AddLayerButtons onAddShape={addShape} onAddText={addText} />
              <ParamControls state={state} options={options} onUpdate={update} onReroll={reroll} />
              <CanvasControls
                resolution={state.resolution}
                background={state.background}
                finish={state.finish}
                onResolutionChange={(resolution) => update('resolution', resolution)}
                onUpdateBackground={updateBackground}
                onUpdateFinish={updateFinish}
              />
              <ExportButton params={state} disabled={state.layers.length === 0} />
              <SpecIO state={state} disabled={state.layers.length === 0} onImport={loadState} />
            </div>
          </aside>
          <div className="centro">
            <PreviewStage
              imageUrl={imageUrl}
              loading={loading}
              error={error}
              aspecto={aspectoDe(state.resolution)}
              cajas={cajas}
              layers={state.layers}
              selectedId={selectedId}
              onSelect={select}
              onMove={(id, position) => updateLayer(id, { position })}
            />
          </div>
          <aside className="lateral lateral-der" aria-label="capas">
            <button
              type="button"
              className="lateral-toggle"
              aria-expanded={derAbierta}
              onClick={alternarDer}
              title={derAbierta ? 'esconder las capas' : 'mostrar las capas'}
            >
              {derAbierta ? `capas (${state.layers.length}) ›` : `‹ capas (${state.layers.length})`}
            </button>
            <div className="lateral-cuerpo" hidden={!derAbierta}>
              <LayerStack
                layers={state.layers}
                options={options}
                selectedId={selectedId}
                onSelect={select}
                onUpdate={updateLayer}
                onMove={moveLayer}
                onRemove={removeLayer}
                onDuplicate={duplicateLayer}
              />
            </div>
          </aside>
        </main>
      ) : (
        <RecolorView />
      )}
    </div>
  )
}
