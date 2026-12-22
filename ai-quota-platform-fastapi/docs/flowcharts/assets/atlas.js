// 使用事件委托避免给每幅图重复绑定监听器。
document.addEventListener('click',event=>{
  const button=event.target.closest('button[data-zoom]');if(!button)return;
  // 每张图片使用自己的原始宽度，宽图也可以恢复 100% 逐字查看。
  const figure=button.closest('.diagram'),img=figure.querySelector('img'),frame=figure.querySelector('.diagram-scroll');
  const natural=Number(img.dataset.width),current=img.getBoundingClientRect().width;
  const mode=button.dataset.zoom;
  const width=mode==='fit'?Math.min(natural,frame.clientWidth-28):mode==='reset'?natural:Math.max(200,current*(mode==='in'?1.25:0.8));
  img.style.width=width+'px';
});
