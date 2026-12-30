// Läuft vor dem ersten Zeichnen, damit das Design nicht umspringt.
try { const t = localStorage.getItem('design'); if (t === 'light' || t === 'dark') document.documentElement.dataset.theme = t; } catch { /* Speicher gesperrt */ }
