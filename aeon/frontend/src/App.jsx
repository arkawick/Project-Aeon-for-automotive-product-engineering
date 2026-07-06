import { BrowserRouter, Routes, Route } from 'react-router-dom'
import Sidebar from './components/Sidebar.jsx'
import Dashboard from './pages/Dashboard.jsx'
import DesignAnalysis from './pages/DesignAnalysis.jsx'
import RiskRegister from './pages/RiskRegister.jsx'
import DataSources from './pages/DataSources.jsx'
import Assistant from './pages/Assistant.jsx'
import ImpactAnalysis from './pages/ImpactAnalysis.jsx'
import CoFailure from './pages/CoFailure.jsx'
import Failures from './pages/Failures.jsx'
import GraphView from './pages/GraphView.jsx'

function Layout({ children }) {
  return (
    <div className="flex h-screen bg-aeon-dark overflow-hidden">
      <Sidebar />
      <main className="flex-1 overflow-y-auto p-6">
        {children}
      </main>
    </div>
  )
}

function FullLayout({ children }) {
  return (
    <div className="flex h-screen bg-aeon-dark overflow-hidden">
      <Sidebar />
      <main className="flex-1 overflow-hidden">
        {children}
      </main>
    </div>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Layout><Dashboard /></Layout>} />
        <Route path="/design" element={<Layout><DesignAnalysis /></Layout>} />
        <Route path="/register" element={<Layout><RiskRegister /></Layout>} />
        <Route path="/sources" element={<Layout><DataSources /></Layout>} />
        <Route path="/assistant" element={<Layout><Assistant /></Layout>} />
        <Route path="/impact" element={<FullLayout><ImpactAnalysis /></FullLayout>} />
        <Route path="/cofailure" element={<Layout><CoFailure /></Layout>} />
        <Route path="/failures" element={<Layout><Failures /></Layout>} />
        <Route path="/graph" element={<FullLayout><GraphView /></FullLayout>} />
      </Routes>
    </BrowserRouter>
  )
}
