// Animação do clique (mouse, toque ou teclado): um anel nasce no botão e some abrindo, e o botão encolhe e volta.
// No menu, na faixa e nas abas, que cortariam o anel, ele fica por dentro. Parados, os botões não têm animação.
// Anima mesmo com "reduzir movimento" (de propósito): é curto e responde a uma ação da pessoa.
document.addEventListener('click', e => {
  const el = e.target.closest?.('.esp-btn, .esp-iconbtn, .esp-nav__item, .esp-rail__btn, .esp-bottomnav__item, [role="tab"]');
  if (!el || el.disabled) return;
  const dentro = !el.matches('.esp-btn, .esp-iconbtn'), estilo = getComputedStyle(el);
  const cor = el.matches('.esp-rail__btn, [role="tab"][aria-selected="true"]') ? estilo.color : estilo.getPropertyValue('--action-accent').trim();
  el.animate([
    {outline: `3px solid ${cor}`, outlineOffset: dentro ? '-3px' : '0px', scale: dentro ? '1' : '.95'},
    {scale: '1', offset: .35},
    {outline: '3px solid transparent', outlineOffset: dentro ? '-3px' : '12px', scale: '1'},
  ], {duration: 700, easing: 'cubic-bezier(.2,.8,.2,1)'});
}, true);  // na captura: antes de o clique redesenhar ou trocar a tela
