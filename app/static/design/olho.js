// Efeito de bola de plasma no olho da marca: brilho, raios da íris até a borda e faíscas subindo. Só canvas, sem biblioteca.
// Embrulha o <svg> num .esfera (o canvas fica por cima e não recebe clique). Pausa com a aba escondida.
// anima mesmo com "reduzir movimento" no sistema (de propósito: é pequeno e só da marca).
function efeitoOlho(svg) {
  // as cores saem do próprio desenho: azuis da íris e vermelho dos vasos
  const [CLARO, AZUL] = [...svg.querySelectorAll('#iris stop')].map(p => p.getAttribute('stop-color')), VASO = svg.querySelector('g[stroke]').getAttribute('stroke');
  const RAIOS = 6, FOLGA = 2.2;  // o canvas é 2,2x o olho, para caber o brilho em volta
  const caixa = document.createElement('span'), tela = document.createElement('canvas'), c = tela.getContext('2d');
  caixa.className = 'esfera'; tela.setAttribute('aria-hidden', 'true');
  caixa.style.cssText = 'position:relative;display:block;flex:none;';
  tela.style.cssText = `position:absolute;left:50%;top:50%;width:${FOLGA * 100}%;height:${FOLGA * 100}%;transform:translate(-50%,-50%);pointer-events:none;`;
  svg.replaceWith(caixa); caixa.append(svg, tela);

  const faiscas = Array.from({length: 46}, (_, i) => ({x: Math.random() * 2 - 1, fase: Math.random(), vel: .25 + Math.random() * .35, tam: .5 + Math.random(),
    cor: [CLARO, AZUL, CLARO, AZUL, VASO][i % 5]}));
  let perto = 0, alvo = 0, anguloMouse = 0, inicio = 0, ultimo = 0;
  addEventListener('mousemove', e => {
    const r = caixa.getBoundingClientRect(), dx = e.clientX - r.left - r.width / 2, dy = e.clientY - r.top - r.height / 2;
    anguloMouse = Math.atan2(dy, dx); alvo = Math.max(0, 1 - Math.hypot(dx, dy) / (r.width * 3));
  });

  function desenhar(s) {  // s = segundos desde o começo
    const L = caixa.clientWidth * FOLGA;
    if (!L) return;
    const px = Math.round(L * Math.min(2, devicePixelRatio || 1));
    if (tela.width !== px) tela.width = tela.height = px;
    c.setTransform(px / L, 0, 0, px / L, 0, 0); c.clearRect(0, 0, L, L);
    perto += (alvo - perto) * .12;
    const R = L / FOLGA * .46, m = L / 2, entrada = Math.min(1, s / 1.2), forca = entrada * (.75 + perto * .5);
    const alfa = v => Math.round(Math.max(0, Math.min(1, v)) * 255).toString(16).padStart(2, '0');

    // brilho em volta e tinta de cristal sobre o globo
    const pulso = .85 + .15 * Math.sin(s * 2.1), g = c.createRadialGradient(m, m, R * .55, m, m, m);
    g.addColorStop(0, AZUL + '00'); g.addColorStop(.3, AZUL + alfa(.42 * forca * pulso));
    g.addColorStop(.5, CLARO + alfa(.34 * forca * pulso)); g.addColorStop(1, CLARO + '00');
    c.fillStyle = g; c.fillRect(0, 0, L, L);

    // raios de plasma: da íris à borda, tremendo, dois deles procuram o mouse
    c.lineCap = c.lineJoin = 'round';
    for (let i = 0; i < RAIOS; i++) {
      let a = i / RAIOS * Math.PI * 2 + s * .35 + Math.sin(s * .9 + i * 2.4) * .5;
      if (i < 2) a += Math.atan2(Math.sin(anguloMouse - a), Math.cos(anguloMouse - a)) * perto * .9;
      c.beginPath();
      for (let k = 0; k <= 8; k++) {
        const t = k / 8, r = R * (.46 + t * .58);
        const treme = (Math.sin(s * 7 + i * 5 + k * 1.7) + Math.sin(s * 13 + i * 3 + k * 2.9) * .6) * .13 * Math.sin(t * Math.PI * .9);
        c[k ? 'lineTo' : 'moveTo'](m + Math.cos(a + treme) * r, m + Math.sin(a + treme) * r);
      }
      const pisca = .55 + .45 * Math.sin(s * 5 + i * 1.9);
      c.strokeStyle = CLARO + alfa(.6 * forca * pisca); c.lineWidth = R * .13; c.stroke();
      c.strokeStyle = AZUL + alfa(.95 * forca * pisca); c.lineWidth = Math.max(.7, R * .045); c.stroke();
    }

    // faíscas quadradas subindo, com balanço e cintilação
    for (const f of faiscas) {
      const t = (f.fase + s * f.vel) % 1, x = m + f.x * R * 1.35 + Math.sin(s * 1.6 + f.fase * 20) * R * .12, y = m + R * 1.5 - t * R * 3;
      c.globalAlpha = Math.max(0, Math.sin(t * Math.PI) * forca * (.5 + .5 * Math.sin(s * 6 + f.fase * 40)));
      const d = Math.max(.8, R * .06 * f.tam); c.fillStyle = f.cor; c.fillRect(x - d / 2, y - d / 2, d, d);
    }
    c.globalAlpha = 1;
  }

  (function quadro(agora) {  // ~30 quadros por segundo, com a aba escondida, o navegador para de chamar
    requestAnimationFrame(quadro);
    if (!agora || agora - ultimo < 32) return;
    ultimo = agora; inicio ||= agora; desenhar((agora - inicio) / 1000);
  })();
  return caixa;
}
