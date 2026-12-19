import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { parseFrame, type Citation } from '../lib/api'
import { linkCitations } from '../lib/citations'
import { CitedText } from './CitedText'

const cite: Citation = {
  n: 1, chunk_id: 'c1', document_id: 'd1', file_name: 'crypto.pdf', file_type: 'pdf',
  locator: 'p. 4', page: 4, heading: null, text: 'RSA uses a key pair.', score: 0.9,
}

describe('citations', () => {
  it('turns markers into links but leaves real links alone', () => {
    expect(linkCitations('A [1][2].')).toBe('A [1](#cite-1)[2](#cite-2).')
    expect(linkCitations('[docs](https://x.y)')).toBe('[docs](https://x.y)')
  })

  it('renders clickable chips only for known citations', () => {
    const onCite = vi.fn()
    render(<CitedText text="RSA is asymmetric [1] and old [9]." citations={[cite]} onCite={onCite} />)
    fireEvent.click(screen.getByRole('button', { name: '1' }))
    expect(onCite).toHaveBeenCalledWith(cite)
    expect(screen.queryByRole('button', { name: '9' })).toBeNull()
  })

  it('parses server-sent event frames', () => {
    const events: unknown[] = []
    parseFrame('event: token\ndata: {"type":"token","text":"Hi"}', (e) => events.push(e))
    expect(events).toEqual([{ type: 'token', text: 'Hi' }])
  })
})
