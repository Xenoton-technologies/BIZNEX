$(function(){
  $('#menuToggle').on('click',function(){ $('#sidebar').toggleClass('open'); });
  $(document).on('click',function(e){ if($(window).width()<992 && !$(e.target).closest('#sidebar,#menuToggle').length){ $('#sidebar').removeClass('open'); } });
  $('[data-confirm]').on('click',function(){ return confirm($(this).data('confirm')); });
  $('#sidebarCollapse').on('click',function(){
    $('#sidebar').toggleClass('collapsed');
  });

  var popupTriggers=Array.prototype.slice.call(document.querySelectorAll('.sidebar-popup-trigger'));
  var sidebarPopups=Array.prototype.slice.call(document.querySelectorAll('.sidebar-popup'));
  function closeSidebarPopups(restoreFocus){
    sidebarPopups.forEach(function(popup){
      popup.classList.remove('show');
      popup.setAttribute('aria-hidden','true');
      popup.style.left='';
      popup.style.top='';
    });
    popupTriggers.forEach(function(trigger){
      var wasExpanded=trigger.getAttribute('aria-expanded')==='true';
      trigger.setAttribute('aria-expanded','false');
      trigger.classList.remove('active');
      if(restoreFocus && wasExpanded)trigger.focus();
    });
  }
  popupTriggers.forEach(function(trigger){
    trigger.addEventListener('click',function(event){
      event.stopPropagation();
      var popup=document.getElementById(trigger.dataset.popup);
      var shouldOpen=!popup.classList.contains('show');
      closeSidebarPopups(false);
      if(!shouldOpen)return;
      popup.classList.add('show');
      popup.setAttribute('aria-hidden','false');
      trigger.setAttribute('aria-expanded','true');
      trigger.classList.add('active');
      var sidebar=document.getElementById('sidebar');
      var triggerRect=trigger.getBoundingClientRect();
      var sidebarRect=sidebar.getBoundingClientRect();
      var popupRect=popup.getBoundingClientRect();
      var maxLeft=window.innerWidth-popupRect.width-12;
      var left=Math.min(sidebarRect.right+8,maxLeft);
      var maxTop=window.innerHeight-popupRect.height-12;
      var top=Math.min(Math.max(12,triggerRect.top),Math.max(12,maxTop));
      popup.style.left=Math.max(12,left)+'px';
      popup.style.top=top+'px';
      var firstLink=popup.querySelector('a');
      if(firstLink)firstLink.focus();
    });
  });
  document.addEventListener('click',function(event){
    if(!event.target.closest('.sidebar-popup')&&!event.target.closest('.sidebar-popup-trigger'))closeSidebarPopups(false);
  });
  sidebarPopups.forEach(function(popup){
    popup.addEventListener('click',function(event){
      if(event.target.closest('a'))closeSidebarPopups(false);
    });
  });
  document.addEventListener('keydown',function(event){
    if(event.key==='Escape')closeSidebarPopups(true);
  });
  window.addEventListener('resize',function(){closeSidebarPopups(false);});

  function updateThemeIcon(){
    var dark=document.documentElement.classList.contains('theme-dark');
    $('#themeToggle i').attr('class',dark?'bi bi-sun':'bi bi-moon');
    $('#themeToggle').attr('aria-label',dark?'Switch to light theme':'Switch to dark theme');
  }
  function saveThemePreference(mode,accent){
    var token=$('#themePreferenceForm input[name=csrfmiddlewaretoken]').val();
    return $.ajax({
      url:'/auth/theme-preference/',
      method:'POST',
      data:{theme_mode:mode,accent:accent},
      headers:{'X-CSRFToken':token}
    });
  }
  $('#themeToggle').on('click',function(){
    var root=document.documentElement;
    var priorMode=root.dataset.theme || 'light';
    var priorDark=root.classList.contains('theme-dark');
    var nextMode=priorDark?'light':'dark';
    root.dataset.theme=nextMode;
    root.classList.toggle('theme-dark',nextMode==='dark');
    $('#appearanceMode').val(nextMode);
    updateThemeIcon();
    saveThemePreference(nextMode,root.dataset.accent || 'ocean').fail(function(){
      root.dataset.theme=priorMode;
      root.classList.toggle('theme-dark',priorDark);
      $('#appearanceMode').val(priorMode);
      updateThemeIcon();
      window.alert('Theme could not be saved. Please try again.');
    });
  });
  updateThemeIcon();
  if(window.matchMedia){
    var systemTheme=window.matchMedia('(prefers-color-scheme: dark)');
    var applySystemTheme=function(){
      if(document.documentElement.dataset.theme==='system'){
        document.documentElement.classList.toggle('theme-dark',systemTheme.matches);
        updateThemeIcon();
      }
    };
    if(systemTheme.addEventListener)systemTheme.addEventListener('change',applySystemTheme);
    else if(systemTheme.addListener)systemTheme.addListener(applySystemTheme);
  }
  function refreshNotificationCount(){
    var badge=document.getElementById('notificationBadge');
    if(!badge || document.documentElement.dataset.authenticated!=='true')return;
    fetch('/notifications/count/',{headers:{'Accept':'application/json','X-Requested-With':'XMLHttpRequest'}}).then(function(r){
      if(!r.ok)return null;
      return r.json();
    }).then(function(data){
      if(!data || typeof data.count!=='number')return;
      badge.textContent=data.count;
      badge.hidden=data.count<1;
    }).catch(function(){});
  }
  if(document.documentElement.dataset.authenticated==='true' && document.getElementById('notificationBadge')){
    refreshNotificationCount();
    window.setInterval(refreshNotificationCount,60000);
  }

  $('#aiFloatButton').on('click',function(){ $('#aiFloatingPanel').toggleClass('open'); $('#aiFloatInput').trigger('focus'); });
  $('#aiFloatClose').on('click',function(){ $('#aiFloatingPanel').removeClass('open'); });
  $('#aiFloatForm').on('submit',function(event){
    event.preventDefault();
    var input = $('#aiFloatInput');
    var text = input.val().trim();
    if (!text) return;
    var messages = $('#aiFloatMessages');
    messages.append($('<div class="ai-message user"></div>').text(text));
    input.val('');
    $.ajax({
      url:'/ai-assistant/send/',
      method:'POST',
      data:$(this).serializeArray().concat([{name:'message',value:text}]),
      headers:{'X-Requested-With':'XMLHttpRequest'},
      success:function(payload){ messages.append($('<div class="ai-message assistant"></div>').text(payload.message)); if(payload.data && payload.data.meetings){ } messages.scrollTop(messages[0].scrollHeight); },
      error:function(xhr){ var payload=xhr.responseJSON||{}; messages.append($('<div class="ai-message system"></div>').text(payload.error||'Unable to process request.')); messages.scrollTop(messages[0].scrollHeight); }
    });
  });
});
