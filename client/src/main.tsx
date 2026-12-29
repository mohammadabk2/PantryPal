import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Routes, Route } from 'react-router'
import './styles/main.css'
import './styles/theme-choice.css'
import './i18n'
import App from './pages/App.tsx'
import Login from './pages/Login.tsx'
import Signup from './pages/Signup.tsx'
import BarcodeDemo from './pages/BarcodeDemo.tsx'
import Pantry from './pages/Pantry.tsx'
import NotFound from './pages/NotFound.tsx'
import Recipes from './pages/Recipes.tsx'
import RecipeDetail from './pages/RecipeDetail.tsx'
import Settings from './pages/Settings.tsx'
import ScanReceipt from './pages/ScanReceipt.tsx'
import ShoppingList from './pages/ShoppingList.tsx'
import { AuthProvider } from './auth/AuthProvider.tsx'
import RequireAuth from './auth/RequireAuth.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<App />} />
          <Route path="/login" element={<Login />} />
          <Route path="/signup" element={<Signup />} />
          <Route path="/barcode-demo" element={<BarcodeDemo />} />
          {/* Pages that need a logged-in user go inside this route. */}
          <Route element={<RequireAuth />}>
            <Route path="/recipes" element={<Recipes />} />
            <Route path="/recipes/:id" element={<RecipeDetail />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="/pantry" element={<Pantry />} />
            <Route path="/pantry/scan-receipt" element={<ScanReceipt />} />
            <Route path="/shopping-list" element={<ShoppingList />} />
          </Route>
          <Route path="*" element={<NotFound />} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  </StrictMode>,
)