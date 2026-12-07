// aplica o tema salvo antes de a página aparecer (sem piscar), quem troca é o botão da interface.html
try { if (localStorage.getItem('tema') === 'dark') document.documentElement.dataset.theme = 'dark'; } catch { /* sem armazenamento: fica o claro */ }
