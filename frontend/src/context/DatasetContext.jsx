import { createContext, useContext } from 'react'
import { useApi } from '../hooks/useApi'

const Ctx = createContext({ info: null, error: null, loading: true, reload: () => {} })

export function DatasetProvider({ children }) {
  const { data, error, loading, reload } = useApi('/api/dataset/info')
  return <Ctx.Provider value={{ info: data, error, loading, reload }}>{children}</Ctx.Provider>
}
export const useDataset = () => useContext(Ctx)
