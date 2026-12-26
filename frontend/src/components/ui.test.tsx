import { fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'
import { isWebUrl } from '../lib/url'
import { ExternalLink, Segmented } from './ui'

function Modes() {
  const [mode, setMode] = useState('hybrid')
  return (
    <Segmented
      label="Retrieval mode"
      value={mode}
      onChange={setMode}
      options={[
        { value: 'hybrid', label: 'Hybrid' },
        { value: 'lexical', label: 'Keyword' },
        { value: 'semantic', label: 'Semantic' },
      ]}
    />
  )
}

describe('Segmented (ARIA radio group)', () => {
  it('has one tab stop, on the checked option', () => {
    render(<Modes />)
    expect(screen.getByRole('radio', { name: 'Hybrid' })).toHaveAttribute('tabindex', '0')
    expect(screen.getByRole('radio', { name: 'Keyword' })).toHaveAttribute('tabindex', '-1')
    expect(screen.getByRole('radio', { name: 'Semantic' })).toHaveAttribute('tabindex', '-1')
  })

  it('arrow keys move focus and selection, wrapping at the ends', () => {
    render(<Modes />)
    const hybrid = screen.getByRole('radio', { name: 'Hybrid' })
    hybrid.focus()
    fireEvent.keyDown(hybrid, { key: 'ArrowRight' })
    const keyword = screen.getByRole('radio', { name: 'Keyword' })
    expect(keyword).toHaveAttribute('aria-checked', 'true')
    expect(keyword).toHaveFocus()
    expect(keyword).toHaveAttribute('tabindex', '0')

    fireEvent.keyDown(keyword, { key: 'ArrowLeft' })
    fireEvent.keyDown(screen.getByRole('radio', { name: 'Hybrid' }), { key: 'ArrowLeft' })
    expect(screen.getByRole('radio', { name: 'Semantic' })).toHaveAttribute('aria-checked', 'true')
    expect(screen.getByRole('radio', { name: 'Semantic' })).toHaveFocus()
  })
})

describe('ExternalLink', () => {
  it('links only http(s) URLs; other schemes from data stay plain text', () => {
    expect(isWebUrl('https://clinicaltrials.gov/study/NCT00000001')).toBe(true)
    expect(isWebUrl('http://example.org/x')).toBe(true)
    for (const bad of ['javascript:alert(1)', ' JavaScript:alert(1)', 'data:text/html,<b>x</b>', 'vbscript:x', '/relative', '']) {
      expect(isWebUrl(bad)).toBe(false)
    }
    render(
      <>
        <ExternalLink href="https://pubmed.ncbi.nlm.nih.gov/1/">safe</ExternalLink>
        <ExternalLink href="javascript:alert(1)">unsafe</ExternalLink>
      </>,
    )
    expect(screen.getByRole('link', { name: /safe/ })).toHaveAttribute('href', 'https://pubmed.ncbi.nlm.nih.gov/1/')
    expect(screen.getByRole('link', { name: /safe/ })).toHaveAttribute('rel', 'noreferrer noopener')
    expect(screen.queryByRole('link', { name: /unsafe/ })).toBeNull()
    expect(screen.getByText('unsafe')).toBeInTheDocument()
  })
})
