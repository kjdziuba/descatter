// Dev server proxies the API to the local Python backend. Both bind to 127.0.0.1.
export default {
  server: { host: '127.0.0.1', port: 5173, proxy: { '/api': 'http://127.0.0.1:8765', '/scenes-data': 'http://127.0.0.1:8765' } },
  build: {
    outDir: 'dist', sourcemap: false, chunkSizeWarningLimit: 1500,
    rollupOptions: { input: { main: 'index.html', scenes: 'scenes.html' } },
  },
};
