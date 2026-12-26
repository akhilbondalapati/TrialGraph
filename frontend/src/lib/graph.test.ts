import { describe, expect, it } from 'vitest'
import { subgraph } from '../test/fixtures'
import { directNodeKey, fromResponse, mergeGraph, toElements } from './graph'

describe('graph helpers', () => {
  it('recognizes typed identifiers', () => {
    expect(directNodeKey('nct01234567')).toBe('trial:NCT01234567')
    expect(directNodeKey('PMID: 31562799')).toBe('publication:31562799')
    expect(directNodeKey('drug:CHEMBL25')).toBe('drug:CHEMBL25')
    expect(directNodeKey('aspirin')).toBeNull()
    expect(directNodeKey('foo:bar')).toBeNull()
  })

  it('places expanded nodes one ring beyond the node they came from', () => {
    const base = fromResponse(subgraph.nodes, subgraph.edges, subgraph.depth_of)
    const extra = fromResponse(
      [{ ...subgraph.nodes[1] }, { key: 'drug:CHEMBL_B', type: 'drug', label: 'B', degree: 1, degree_all: 1, source_url: null, attributes: {} }],
      [{ ...subgraph.edges[0], id: 99, source: 'drug:CHEMBL_B' }],
      { 'target:ENSG_1': 0, 'drug:CHEMBL_B': 1 },
    )
    const merged = mergeGraph(base, extra, 'target:ENSG_1')
    expect(merged.depth.get('drug:CHEMBL_B')).toBe(2)
    expect(merged.depth.get('target:ENSG_1')).toBe(1) // existing nodes keep their depth
    expect(merged.edges.has(99)).toBe(true)
    expect(base.edges.has(99)).toBe(false) // inputs are not mutated
  })

  it('emits cytoscape elements, flags inferred edges and drops dangling ones', () => {
    const g = fromResponse(subgraph.nodes, [...subgraph.edges, { ...subgraph.edges[0], id: 50, target: 'target:MISSING' }], subgraph.depth_of)
    const els = toElements(g, subgraph.seed)
    const edges = els.filter((e) => e.group === 'edges')
    expect(edges.map((e) => e.data.id)).toEqual(['e1', 'e2', 'e3'])
    expect(edges.find((e) => e.data.id === 'e2')?.data).toMatchObject({ inferred: 1 })
    const seed = els.find((e) => e.data.id === subgraph.seed)
    expect(seed?.data).toMatchObject({ seed: 1, ring: 1, label: 'DRUGAMAB' })
    expect(els.find((e) => e.data.id === 'trial:NCT00000001')?.data).toMatchObject({ label: 'NCT00000001', ring: 0 })
  })
})
