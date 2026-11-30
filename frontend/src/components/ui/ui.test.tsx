import { act, fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import ErrorBoundary from '../ErrorBoundary'
import { ConfirmButton, Toggle } from './index'

describe('Toggle', () => {
  it('is an accessible switch that reports the next value', () => {
    const onChange = vi.fn()
    render(<Toggle label="Split this bill" checked={false} onChange={onChange} />)
    const sw = screen.getByRole('switch', { name: 'Split this bill' })
    expect(sw).toHaveAttribute('aria-checked', 'false')
    fireEvent.click(sw)
    expect(onChange).toHaveBeenCalledWith(true)
  })
})

describe('ConfirmButton', () => {
  it('needs a second click to fire, and disarms itself after 3s', () => {
    vi.useFakeTimers()
    const onConfirm = vi.fn()
    render(<ConfirmButton onConfirm={onConfirm} label="Really delete?">Delete</ConfirmButton>)
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    expect(onConfirm).not.toHaveBeenCalled()
    act(() => { vi.advanceTimersByTime(3100) })
    expect(screen.getByRole('button', { name: 'Delete' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Delete' }))
    fireEvent.click(screen.getByRole('button', { name: 'Really delete?' }))
    expect(onConfirm).toHaveBeenCalledOnce()
    vi.useRealTimers()
  })
})

describe('ErrorBoundary', () => {
  function Boom(): JSX.Element { throw new Error('kaboom') }
  it('contains a crashing screen and recovers when the route changes', () => {
    const spy = vi.spyOn(console, 'error').mockImplementation(() => {})
    const { rerender } = render(<ErrorBoundary resetKey="/a"><Boom /></ErrorBoundary>)
    expect(screen.getByRole('alert')).toHaveTextContent('This screen hit an error')
    rerender(<ErrorBoundary resetKey="/b"><p>Healthy page</p></ErrorBoundary>)
    expect(screen.getByText('Healthy page')).toBeInTheDocument()
    spy.mockRestore()
  })
})
