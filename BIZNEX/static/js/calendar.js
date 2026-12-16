(function () {
  var grid = document.getElementById('calendarGrid');
  var picker = document.getElementById('calendarPicker');
  if (!grid || !picker) return;
  var events = [];
  var eventNode = document.getElementById('calendarEvents');
  if (eventNode) {
    events = Array.from(eventNode.querySelectorAll('[data-date]')).map(function (node) {
      return {
        id: node.dataset.id,
        title: node.dataset.title,
        date: node.dataset.date,
        time: node.dataset.time,
        status: node.dataset.status
      };
    });
  }
  var visible = new Date();
  var today = new Date();
  var selected = iso(today);

  function iso(date) {
    return date.getFullYear() + '-' + String(date.getMonth() + 1).padStart(2, '0') + '-' + String(date.getDate()).padStart(2, '0');
  }

  function updateSelected(dateText) {
    selected = dateText;
    var date = new Date(dateText + 'T12:00:00');
    var label = document.getElementById('selectedDateLabel');
    var meetings = document.getElementById('selectedDateMeetings');
    var createLink = document.getElementById('createForSelectedDate');
    var headerCreateLink = document.getElementById('createMeetingFromCalendar');
    if (label) label.textContent = date.toLocaleDateString(undefined, {month:'short', day:'numeric', year:'numeric'});
    if (createLink) createLink.href = '/meetings/create/?date=' + dateText;
    if (headerCreateLink) headerCreateLink.href = '/meetings/create/?date=' + dateText;
    if (meetings) {
      meetings.innerHTML = '';
      var matches = events.filter(function (event) { return event.date === dateText && event.status !== 'cancelled'; });
      if (!matches.length) {
        meetings.innerHTML = '<p class="small text-muted">No meetings on this date.</p>';
      } else {
        matches.forEach(function (event) {
          var item = document.createElement('div');
          item.className = 'calendar-event-card';
          item.innerHTML = '<div><strong></strong><div class="small text-muted"></div></div>';
          item.querySelector('strong').textContent = event.title;
          item.querySelector('.small').textContent = event.time;
          meetings.appendChild(item);
        });
      }
    }
  }

  function render() {
    var year = visible.getFullYear();
    var month = visible.getMonth();
    picker.value = year + '-' + String(month + 1).padStart(2, '0');
    grid.innerHTML = '';
    ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].forEach(function (name) {
      var label = document.createElement('div');
      label.className = 'calendar-weekday';
      label.textContent = name;
      grid.appendChild(label);
    });
    var first = new Date(year, month, 1);
    var start = new Date(year, month, 1 - first.getDay());
    for (var index = 0; index < 42; index++) {
      var date = new Date(start);
      date.setDate(start.getDate() + index);
      var cell = document.createElement('div');
      cell.className = 'calendar-day';
      if (date.getMonth() !== month) cell.classList.add('outside');
      if (iso(date) === iso(today)) cell.classList.add('today');
      if (iso(date) === selected) cell.classList.add('selected');
      var number = document.createElement('button');
      number.type = 'button';
      number.className = 'calendar-date';
      number.textContent = date.getDate();
      number.addEventListener('click', function (selected) {
        picker.value = selected.slice(0, 7);
        visible = new Date(selected + 'T12:00:00');
        updateSelected(selected);
        render();
      }.bind(null, iso(date)));
      cell.appendChild(number);
      events.filter(function (event) { return event.date === iso(date) && event.status !== 'cancelled'; }).forEach(function (event) {
        var item = document.createElement('div');
        item.className = 'calendar-event';
        item.textContent = event.time + ' · ' + event.title;
        cell.appendChild(item);
      });
      grid.appendChild(cell);
    }
  }

  document.getElementById('calendarPrev').addEventListener('click', function () {
    visible = new Date(visible.getFullYear(), visible.getMonth() - 1, 1);
    render();
    updateSelected(selected);
  });
  document.getElementById('calendarNext').addEventListener('click', function () {
    visible = new Date(visible.getFullYear(), visible.getMonth() + 1, 1);
    render();
    updateSelected(selected);
  });
  document.getElementById('calendarToday').addEventListener('click', function () {
    visible = new Date();
    selected = iso(today);
    render();
    updateSelected(selected);
  });
  picker.addEventListener('change', function () {
    if (!picker.value) return;
    var parts = picker.value.split('-');
    visible = new Date(Number(parts[0]), Number(parts[1]) - 1, 1);
    render();
  });
  document.querySelectorAll('[data-view]').forEach(function (button) {
    button.addEventListener('click', function () {
      document.querySelectorAll('[data-view]').forEach(function (item) { item.classList.remove('active'); });
      button.classList.add('active');
      grid.classList.toggle('agenda-view', button.dataset.view === 'agenda');
    });
  });
  render();
  updateSelected(selected);
})();
