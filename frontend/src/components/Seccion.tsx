import type { ReactNode } from 'react'

type Props = {
  titulo: string
  abierta?: boolean
  children: ReactNode
}

// Apartado expandible de las barras laterales. `<details>` nativo: abre y
// cierra con teclado y lector de pantalla sin JS propio. `abierta` es solo
// el estado inicial; después lo maneja el navegador.
export function Seccion({ titulo, abierta = true, children }: Props) {
  return (
    <details className="panel seccion" open={abierta}>
      <summary>{titulo}</summary>
      <div className="seccion-cuerpo">{children}</div>
    </details>
  )
}
