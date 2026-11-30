import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { CategoryList, SplitDonut } from './index'

const cat = (name: string, spent: string, share: number) => ({ name, spent, share, color: '#0ea5e9', count: 1 })

describe('CategoryList', () => {
  it('shows the top categories and folds the tail into "Other"', () => {
    const data = [cat('Food', '500', 0.5), cat('Travel', '300', 0.3), cat('Books', '120', 0.12), cat('Gifts', '80', 0.08)]
    render(<CategoryList data={data} limit={2} />)
    expect(screen.getByText('Food')).toBeInTheDocument()
    expect(screen.getByText('Travel')).toBeInTheDocument()
    expect(screen.getByText('Other (2)')).toBeInTheDocument()
    expect(screen.getByText('₹200')).toBeInTheDocument() // 120 + 80
    expect(screen.queryByText('Books')).not.toBeInTheDocument()
  })
  it('hides categories with nothing spent (e.g. fully refunded)', () => {
    render(<CategoryList data={[cat('Food', '500', 1), cat('Shopping', '0', 0)]} />)
    expect(screen.queryByText('Shopping')).not.toBeInTheDocument()
  })
})

describe('SplitDonut', () => {
  it('labels the share spent on others', () => {
    render(<SplitDonut a={530} b={470} />)
    expect(screen.getByText('47%')).toBeInTheDocument()
  })
  it('shows a dash instead of NaN% when nothing was spent', () => {
    render(<SplitDonut a={0} b={0} />)
    expect(screen.getByText('—')).toBeInTheDocument()
  })
})
