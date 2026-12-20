const menu = document.getElementById('menu');
if (menu) menu.onclick = () => document.body.classList.toggle(matchMedia('(max-width:800px)').matches ? 'open' : 'closed');
const dialog = document.getElementById('confirm');
document.querySelectorAll('form[data-confirm]').forEach(form => form.onsubmit = event => {
  event.preventDefault();
  const [yes, no] = dialog.querySelectorAll('button');
  yes.onclick = () => form.submit();
  no.onclick = () => dialog.close();
  dialog.showModal();
});
// تعديل أي صلاحية يفعّل «تخصيص الصلاحيات» تلقائيًا.
document.querySelectorAll('[name=perm]').forEach(box => box.addEventListener('change', () => {
  box.form.elements.custom.checked = true;
}));
