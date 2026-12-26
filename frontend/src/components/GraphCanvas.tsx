import cytoscape, { type Core, type ElementDefinition, type LayoutOptions } from 'cytoscape'
import { useEffect, useRef } from 'react'
import type { PathHighlight } from '../lib/graph'

export type Selection = { kind: 'node'; id: string } | { kind: 'edge'; id: number } | null

const STYLE: cytoscape.StylesheetJson = [
  {
    selector: 'node',
    style: {
      'background-color': 'data(color)',
      shape: 'data(shape)' as never,
      width: 'data(size)',
      height: 'data(size)',
      label: 'data(label)',
      'font-size': 9,
      color: '#33415c',
      'text-valign': 'bottom',
      'text-margin-y': 3,
      'text-max-width': '110px',
      'text-wrap': 'ellipsis',
      'text-background-color': '#ffffff',
      'text-background-opacity': 0.75,
      'text-background-padding': '1px',
    },
  },
  { selector: 'node[seed = 1]', style: { 'border-width': 3, 'border-color': '#0b1220' } },
  {
    selector: 'edge',
    style: {
      width: 'data(width)',
      'line-color': '#a3aec4',
      'target-arrow-color': '#a3aec4',
      'target-arrow-shape': 'triangle',
      'arrow-scale': 0.7,
      'curve-style': 'bezier',
      opacity: 0.85,
    },
  },
  {
    selector: 'edge[inferred = 1]',
    style: { 'line-style': 'dashed', 'line-color': '#d97706', 'target-arrow-color': '#d97706' },
  },
  { selector: '.faded', style: { opacity: 0.12 } },
  { selector: 'node.hl', style: { 'border-width': 2, 'border-color': '#2563eb' } },
  {
    selector: 'edge.hl',
    style: {
      'line-color': '#2563eb',
      'target-arrow-color': '#2563eb',
      width: 3,
      'z-index': 10,
      label: 'data(label)',
      'font-size': 8,
      color: '#1d4ed8',
      'text-rotation': 'autorotate',
      'text-background-color': '#ffffff',
      'text-background-opacity': 0.9,
    },
  },
  { selector: 'node:selected', style: { 'border-width': 4, 'border-color': '#2563eb' } },
  {
    selector: 'edge:selected',
    style: {
      'line-color': '#1d4ed8',
      'target-arrow-color': '#1d4ed8',
      width: 4,
      label: 'data(label)',
      'font-size': 9,
      'text-rotation': 'autorotate',
      'text-background-color': '#ffffff',
      'text-background-opacity': 0.9,
    },
  },
]

/**
 * Thin imperative wrapper around Cytoscape. React owns the data; this component only
 * mirrors it into the canvas and reports taps back.
 */
export function GraphCanvas({
  elements,
  layout,
  highlight,
  selection,
  onSelect,
  onExpand,
  label,
}: {
  elements: ElementDefinition[]
  layout: LayoutOptions
  highlight?: PathHighlight
  selection: Selection
  onSelect: (s: Selection) => void
  onExpand?: (nodeKey: string) => void
  label: string
}) {
  const container = useRef<HTMLDivElement>(null)
  const cy = useRef<Core | null>(null)
  const handlers = useRef({ onSelect, onExpand })

  useEffect(() => {
    handlers.current = { onSelect, onExpand }
  })

  useEffect(() => {
    const c = cytoscape({
      container: container.current,
      style: STYLE,
      minZoom: 0.15,
      maxZoom: 3,
      wheelSensitivity: 0.3,
      boxSelectionEnabled: false,
    })
    c.on('tap', 'node', (e) => handlers.current.onSelect({ kind: 'node', id: e.target.id() }))
    c.on('tap', 'edge', (e) => handlers.current.onSelect({ kind: 'edge', id: Number(e.target.id().slice(1)) }))
    c.on('tap', (e) => {
      if (e.target === c) handlers.current.onSelect(null)
    })
    c.on('dbltap', 'node', (e) => handlers.current.onExpand?.(e.target.id()))
    cy.current = c
    return () => {
      c.destroy()
      cy.current = null
    }
  }, [])

  useEffect(() => {
    const c = cy.current
    if (!c) return
    c.batch(() => {
      c.elements().remove()
      c.add(elements)
    })
    c.layout({ ...layout, animate: false, fit: true, padding: 30 } as LayoutOptions).run()
  }, [elements, layout])

  useEffect(() => {
    const c = cy.current
    if (!c) return
    c.batch(() => {
      c.elements().removeClass('faded hl')
      if (highlight && (highlight.nodes.size || highlight.edges.size)) {
        c.elements().addClass('faded')
        highlight.nodes.forEach((k) => c.getElementById(k).removeClass('faded').addClass('hl'))
        highlight.edges.forEach((id) => c.getElementById(`e${id}`).removeClass('faded').addClass('hl'))
      }
      c.elements().unselect()
      if (selection) c.getElementById(selection.kind === 'node' ? selection.id : `e${selection.id}`).select()
    })
  }, [highlight, selection, elements])

  return (
    <div
      ref={container}
      role="img"
      aria-label={label}
      className="h-full min-h-[28rem] w-full rounded-lg border border-ink-100 bg-white"
      data-testid="graph-canvas"
    />
  )
}
