import type { ShapeKind } from '../api/client'

// Nombres en pantalla de cada figura, compartidos por la pila de capas y
// el panel de ajustes.
export const SHAPE_LABELS: Record<ShapeKind, string> = {
  rect: 'rectángulo',
  circle: 'círculo',
  triangle: 'triángulo',
  diamond: 'rombo',
  polygon: 'polígono',
  iso: 'isométrica',
}
