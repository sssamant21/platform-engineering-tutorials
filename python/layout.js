const wide = matchMedia('(min-width:821px)');
const contents = document.querySelector('aside details');
function adapt(){contents.open = wide.matches}
wide.addEventListener('change', adapt);
adapt();
