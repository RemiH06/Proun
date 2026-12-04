import { useState } from 'react'
import {
  DEFAULT_RESOLUTION,
  defaultBackground,
  defaultFinish,
  newImageLayer,
  newShapeLayer,
  newTextLayer,
  randomSeed,
  type BackgroundConfig,
  type FinishConfig,
  type LayerConfig,
  type ShapeKind,
} from '../api/client'

export type SpecState = {
  layers: LayerConfig[]
  layoutMode: string
  color: string
  recolorMode: string
  seed: number
  background: BackgroundConfig
  finish: FinishConfig
  resolution: string
}

export function useSpecState() {
  const [state, setState] = useState<SpecState>({
    layers: [],
    layoutMode: 'scatter',
    color: '#3ba7ff',
    recolorMode: 'duotone',
    seed: randomSeed(),
    background: defaultBackground(),
    finish: defaultFinish(),
    resolution: DEFAULT_RESOLUTION,
  })

  // Capa elegida en la pila y en la vista previa. Lo que se agrega queda
  // elegido, como en los programas de dibujo; si la elegida ya no existe
  // (se borró, se importó otro JSON), cuenta la de más arriba.
  const [seleccion, setSeleccion] = useState<string | null>(null)
  const selectedId = state.layers.some((capa) => capa.id === seleccion)
    ? seleccion
    : (state.layers.at(-1)?.id ?? null)

  function update<K extends keyof SpecState>(key: K, value: SpecState[K]) {
    setState((s) => ({ ...s, [key]: value }))
  }

  function reroll() {
    update('seed', randomSeed())
  }

  // Del clic en una miniatura: si esa imagen no está en el lienzo, agrega
  // una capa nueva; si ya está (una o más veces, ver duplicateLayer), las
  // saca todas. Para agregar la misma imagen otra vez sin sacar la
  // primera, se usa el botón "duplicar" del propio submenú, no el clic en
  // la miniatura.
  function toggleImage(path: string, name: string) {
    // Si al final se quitó, este id no existe y la selección cae sola en la
    // de más arriba.
    const nueva = newImageLayer(path, name)
    setSeleccion(nueva.id)
    setState((s) => {
      const yaEsta = s.layers.some((capa) => capa.kind === 'image' && capa.path === path)
      if (yaEsta) {
        return { ...s, layers: s.layers.filter((capa) => !(capa.kind === 'image' && capa.path === path)) }
      }
      return { ...s, layers: [...s.layers, nueva] }
    })
  }

  function addShape(kind: ShapeKind) {
    const nueva = newShapeLayer(kind)
    setSeleccion(nueva.id)
    setState((s) => ({ ...s, layers: [...s.layers, nueva] }))
  }

  function addText() {
    const nueva = newTextLayer()
    setSeleccion(nueva.id)
    setState((s) => ({ ...s, layers: [...s.layers, nueva] }))
  }

  // A partir de acá se identifica la capa por `id`, no por `path`: puede
  // haber dos capas de la misma imagen (u otras del mismo tipo) con
  // ajustes independientes.
  function updateLayer(id: string, patch: Partial<LayerConfig>) {
    setState((s) => ({
      ...s,
      layers: s.layers.map((capa) => (capa.id === id ? ({ ...capa, ...patch } as LayerConfig) : capa)),
    }))
  }

  function removeLayer(id: string) {
    setState((s) => ({ ...s, layers: s.layers.filter((capa) => capa.id !== id) }))
  }

  // Copia la capa (con sus ajustes actuales) con un id nuevo, justo
  // después del original, para que la misma imagen/figura/texto entre dos
  // veces al collage como dos capas que se pueden tocar por separado.
  function duplicateLayer(id: string) {
    const nuevoId = crypto.randomUUID()
    setSeleccion(nuevoId)
    setState((s) => {
      const indice = s.layers.findIndex((capa) => capa.id === id)
      if (indice === -1) return s
      const copia = { ...s.layers[indice], id: nuevoId }
      const layers = [...s.layers]
      layers.splice(indice + 1, 0, copia)
      return { ...s, layers }
    })
  }

  // Lleva la capa a otra posición de la lista, que es su orden de apilado
  // (0 = fondo). Lo usan el arrastre de la lista de capas y sus botones.
  function moveLayer(id: string, destino: number) {
    setState((s) => {
      const origen = s.layers.findIndex((capa) => capa.id === id)
      const hasta = Math.max(0, Math.min(s.layers.length - 1, destino))
      if (origen === -1 || origen === hasta) return s
      const layers = [...s.layers]
      const [capa] = layers.splice(origen, 1)
      layers.splice(hasta, 0, capa)
      return { ...s, layers }
    })
  }

  function updateBackground(patch: Partial<BackgroundConfig>) {
    setState((s) => ({ ...s, background: { ...s.background, ...patch } }))
  }

  function updateFinish(patch: Partial<FinishConfig>) {
    setState((s) => ({ ...s, finish: { ...s.finish, ...patch } }))
  }

  // Reemplaza el estado entero: lo usa la importación de un JSON de spec
  // (parseSpecJson), donde no tiene sentido ir campo por campo.
  function loadState(nuevo: SpecState) {
    setState(nuevo)
  }

  return {
    state,
    selectedId,
    select: setSeleccion,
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
  }
}
