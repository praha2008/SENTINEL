import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import Assistant from './Assistant'

afterEach(() => vi.unstubAllGlobals())
Element.prototype.scrollIntoView = vi.fn()

describe('Assistant page', () => {
  it('sends the question and shows the answer with its data sources', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      answer: 'You spent ₹1,285 on others this month.', sources: ['transactions by purpose'], intent: 'social_spending',
    }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    vi.stubGlobal('fetch', fetchMock)
    render(<Assistant />)
    fireEvent.change(screen.getByLabelText('Question'), { target: { value: 'How much did I spend on others?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText('You spent ₹1,285 on others this month.')).toBeInTheDocument()
    expect(screen.getByText(/transactions by purpose/)).toBeInTheDocument()
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe('/api/assistant/ask')
    expect(JSON.parse(init.body)).toEqual({ question: 'How much did I spend on others?' })
  })

  it('shows API failures as a message instead of crashing', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { message: 'Too many requests' } }), { status: 429 })))
    render(<Assistant />)
    fireEvent.click(screen.getByText('Who owes me money?'))
    expect(await screen.findByText(/Too many requests/)).toBeInTheDocument()
  })
})
