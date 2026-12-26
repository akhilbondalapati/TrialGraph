import { fireEvent, render, screen } from '@testing-library/react'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'
import { Segmented } from './ui'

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
