import { useEffect, useState } from 'react'

type Respuesta<E> = { blob: Blob; extra: E }

type Hecho<P, E> = { params: P; url: string | null; extra: E | null; error: string | null }

// Pide una imagen cada vez que cambian `params` (ya con debounce) y da la
// última que llegó como object URL. `null` en `params` es "nada que pedir".
// El estado solo cambia cuando responde el servidor: "cargando" se deduce
// de que lo último respondido no es lo que se está pidiendo, en vez de
// prenderlo a mano dentro del efecto (eso disparaba un render en cascada).
// `pedir` tiene que ser estable (una función del módulo o con useCallback).
export function useVistaPrevia<P, E>(
  params: P | null,
  pedir: (params: P) => Promise<Respuesta<E>>,
) {
  const [hecho, setHecho] = useState<Hecho<P, E> | null>(null)

  useEffect(() => {
    if (params === null) return
    let vigente = true
    pedir(params).then(
      ({ blob, extra }) => {
        if (vigente) setHecho({ params, url: URL.createObjectURL(blob), extra, error: null })
      },
      (e: unknown) => {
        if (vigente) {
          const error = e instanceof Error ? e.message : 'no se pudo generar la vista previa'
          // Con error se queda la imagen anterior, como antes.
          setHecho((antes) => ({ params, url: antes?.url ?? null, extra: antes?.extra ?? null, error }))
        }
      },
    )
    return () => {
      vigente = false
    }
  }, [params, pedir])

  // Cada URL se libera cuando la reemplaza otra o se desmonta el componente.
  const url = hecho?.url ?? null
  useEffect(() => {
    if (!url) return
    return () => URL.revokeObjectURL(url)
  }, [url])

  if (params === null) return { url: null, extra: null, error: null, loading: false }
  const respondida = hecho?.params === params
  return {
    url,
    extra: hecho?.extra ?? null,
    error: respondida ? hecho.error : null,
    loading: !respondida,
  }
}
