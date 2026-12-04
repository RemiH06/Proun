import { useState } from 'react'
import { exportImage, type ExportParams } from '../api/client'
import { Seccion } from './Seccion'

type Props = {
  params: ExportParams
  disabled: boolean
}

export function ExportButton({ params, disabled }: Props) {
  const [name, setName] = useState('')
  const [status, setStatus] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function exportar() {
    setBusy(true)
    setStatus(null)
    try {
      const { path } = await exportImage({ ...params, name: name.trim() || undefined })
      setStatus(path ? `guardado en ${path}` : 'exportado')
    } catch (e) {
      setStatus(e instanceof Error ? e.message : 'no se pudo exportar')
    } finally {
      setBusy(false)
    }
  }

  return (
    <Seccion titulo="Exportar">
      <p className="muted">{params.resolution}</p>
      <div className="control-group">
        <span className="control-label">Nombre (opcional)</span>
        <input
          type="text"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="mi_wallpaper"
        />
      </div>
      <button className="primary" onClick={exportar} disabled={disabled || busy}>
        {busy ? 'exportando...' : 'exportar'}
      </button>
      {status && <p className="muted">{status}</p>}
    </Seccion>
  )
}
