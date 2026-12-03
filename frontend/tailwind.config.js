export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: { sans: ['Onest', 'ui-sans-serif', 'system-ui', 'Segoe UI', 'sans-serif'] },
      colors: {
        ink: '#0A1020', panel: '#0F182B', raised: '#15203A', line: '#1F2C48',
        text: '#E6ECF8', muted: '#8A99B8', faint: '#5B6B8C',
        mint: '#34D399', sky: '#38BDF8', violet: '#8B5CF6', amber: '#FB923C',
        low: '#34D399', medium: '#FACC15', high: '#FB923C', critical: '#F43F5E',
      },
    },
  },
  plugins: [],
}
