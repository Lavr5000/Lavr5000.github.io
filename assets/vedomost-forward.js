// /vedomost.html forward (R1-52, PO 06.12): the 990 ₽ tile left the builders tab. A bare address leads to the tab;
// an address with parameters (an order link, a bank return) keeps the old way into the order dialog (#vedomost).
(function () {
  var to = location.search ? '/products.html' + location.search + '#vedomost' : '/products.html#catalog';
  location.replace(to);
})();
