(function (window, $) {
  'use strict';

  var METRIC_META = {
    referrals_given: {
      label: 'Referrals Given',
      unit: 'count',
      axisLabel: 'Referrals',
    },
    referrals_received: {
      label: 'Referrals Received',
      unit: 'count',
      axisLabel: 'Referrals',
    },
    revenue_received: {
      label: 'Revenue Received (Won Deals)',
      unit: 'decimal',
      axisLabel: 'Deal Value',
    },
    meetings_completed: {
      label: 'Meetings Completed',
      unit: 'count',
      axisLabel: 'Meetings',
    },
  };

  function formatMetricValue(value, unit) {
    var num = Number(value || 0);
    if (unit === 'decimal') {
      return num.toLocaleString(undefined, {
        minimumFractionDigits: num % 1 === 0 ? 0 : 2,
        maximumFractionDigits: 2,
      });
    }
    return Math.round(num).toLocaleString();
  }

  function niceCeiling(maxVal) {
    if (maxVal <= 0) return 4;
    var magnitude = Math.pow(10, Math.floor(Math.log10(maxVal)));
    var norm = maxVal / magnitude;
    var step = norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10;
    return Math.max(4, Math.ceil(maxVal / (step * magnitude * 0.25)) * (step * magnitude * 0.25));
  }

  function readBootstrapData() {
    var el = document.getElementById('dashboardBootstrapData');
    if (!el) return null;
    try {
      return JSON.parse(el.textContent);
    } catch (e) {
      return null;
    }
  }

  function renderChart(chartData, activeMetric) {
    var svg = document.getElementById('dashboardPerformanceSvg');
    var emptyEl = document.getElementById('dashboardChartEmpty');
    var titleEl = document.getElementById('dashboardChartTitle');
    var totalEl = document.getElementById('dashboardChartTotal');
    var tooltip = document.getElementById('dashboardChartTooltip');
    if (!svg || !chartData) return;

    var meta = METRIC_META[activeMetric] || METRIC_META.referrals_given;
    var labels = chartData.labels || [];
    var fullLabels = chartData.full_labels || labels;
    var values = (chartData.series && chartData.series[activeMetric]) || [];

    if (titleEl) {
      titleEl.textContent = meta.label;
    }

    var sum = values.reduce(function (acc, val) {
      return acc + Number(val || 0);
    }, 0);
    if (totalEl) {
      totalEl.textContent = formatMetricValue(sum, meta.unit) + ' total in period';
    }

    var hasData = values.some(function (v) {
      return Number(v || 0) > 0;
    });
    if (emptyEl) {
      emptyEl.classList.toggle('d-none', hasData);
    }

    var width = 620;
    var height = 280;
    var padLeft = 46;
    var padRight = 18;
    var padTop = 20;
    var padBottom = 34;
    var plotW = width - padLeft - padRight;
    var plotH = height - padTop - padBottom;

    var maxVal = Math.max.apply(null, values.concat([0]));
    var yMax = niceCeiling(maxVal);
    var gridLines = 4;

    var parts = [];
    parts.push(
      '<defs><linearGradient id="biznexChartFill" x1="0" y1="0" x2="0" y2="1">' +
        '<stop offset="0%" stop-color="var(--accent-primary)" stop-opacity="0.28"/>' +
        '<stop offset="100%" stop-color="var(--accent-primary)" stop-opacity="0.02"/>' +
        '</linearGradient></defs>'
    );

    for (var g = 0; g <= gridLines; g += 1) {
      var ratio = g / gridLines;
      var y = padTop + plotH - ratio * plotH;
      var tickVal = yMax * ratio;
      var tickText = meta.unit === 'decimal' && tickVal >= 1000
        ? (tickVal / 1000).toFixed(tickVal % 1000 === 0 ? 0 : 1) + 'k'
        : Math.round(tickVal).toString();
      parts.push(
        '<line x1="' + padLeft + '" y1="' + y.toFixed(1) + '" x2="' + (width - padRight) + '" y2="' + y.toFixed(1) + '" stroke="var(--border-default)" stroke-dasharray="3 3" stroke-width="1"/>'
      );
      parts.push(
        '<text x="' + (padLeft - 8) + '" y="' + (y + 4).toFixed(1) + '" text-anchor="end" fill="var(--text-muted)" font-size="10" font-weight="600">' + tickText + '</text>'
      );
    }

    var count = Math.max(labels.length, 1);
    var coords = [];
    for (var i = 0; i < count; i += 1) {
      var val = Number(values[i] || 0);
      var x = count === 1 ? padLeft + plotW / 2 : padLeft + (i * plotW) / (count - 1);
      var yPos = padTop + plotH - (val / yMax) * plotH;
      coords.push({ x: x, y: yPos, value: val, label: labels[i] || '', fullLabel: fullLabels[i] || '' });
    }

    // Thin X-axis labels cleanly when displaying many lifetime months
    var labelStep = count > 18 ? Math.ceil(count / 8) : count > 10 ? 2 : 1;
    for (var idx = 0; idx < coords.length; idx += 1) {
      if (idx % labelStep === 0 || idx === coords.length - 1) {
        parts.push(
          '<text x="' + coords[idx].x.toFixed(1) + '" y="' + (height - 10) + '" text-anchor="middle" fill="var(--text-muted)" font-size="10" font-weight="600">' +
            coords[idx].label +
            '</text>'
        );
      }
    }

    if (coords.length > 0 && hasData) {
      var linePath = coords
        .map(function (pt, index) {
          return (index === 0 ? 'M' : 'L') + pt.x.toFixed(1) + ' ' + pt.y.toFixed(1);
        })
        .join(' ');
      var areaPath =
        linePath +
        ' L' + coords[coords.length - 1].x.toFixed(1) + ' ' + (padTop + plotH) +
        ' L' + coords[0].x.toFixed(1) + ' ' + (padTop + plotH) + ' Z';

      parts.push('<path d="' + areaPath + '" fill="url(#biznexChartFill)"/>');
      parts.push(
        '<path d="' + linePath + '" fill="none" stroke="var(--accent-primary)" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>'
      );
    }

    for (var p = 0; p < coords.length; p += 1) {
      var pt = coords[p];
      parts.push(
        '<circle class="dash-chart-point" data-index="' + p + '" cx="' + pt.x.toFixed(1) + '" cy="' + pt.y.toFixed(1) + '" r="4.5" fill="var(--surface-elevated)" stroke="var(--accent-primary)" stroke-width="2.2" style="cursor:pointer;"/>'
      );
      parts.push(
        '<circle class="dash-chart-hit" data-index="' + p + '" cx="' + pt.x.toFixed(1) + '" cy="' + pt.y.toFixed(1) + '" r="14" fill="transparent" style="cursor:pointer;"/>'
      );
    }

    svg.innerHTML = parts.join('');
    if (tooltip) tooltip.classList.add('d-none');

    $(svg)
      .off('mouseenter mouseleave focusin focusout')
      .on('mouseenter', '.dash-chart-hit, .dash-chart-point', function () {
        var index = Number($(this).attr('data-index'));
        var pt = coords[index];
        if (!pt || !tooltip) return;
        tooltip.textContent = pt.fullLabel + ': ' + formatMetricValue(pt.value, meta.unit);
        tooltip.style.left = (pt.x / width) * 100 + '%';
        tooltip.style.top = (pt.y / height) * 100 + '%';
        tooltip.classList.remove('d-none');
      })
      .on('mouseleave', '.dash-chart-hit, .dash-chart-point', function () {
        if (tooltip) tooltip.classList.add('d-none');
      });
  }

  function updateCardsFromPayload(payload) {
    if (!payload || !payload.metrics) return;
    var m = payload.metrics;

    $('[data-kpi="revenue_received"]').text(m.revenue_received_display || '0');
    $('[data-kpi="won_deals_count"]').text((m.won_deals_count || 0) + ' won deal' + (m.won_deals_count === 1 ? '' : 's'));
    $('[data-kpi="referrals_received"]').text(m.referrals_received != null ? m.referrals_received : 0);
    $('[data-kpi="referrals_given"]').text(m.referrals_given != null ? m.referrals_given : 0);
    $('[data-kpi="visitors"]').text(m.visitors != null ? m.visitors : 0);
    $('[data-kpi="one_to_one_meetings"]').text(m.one_to_one_meetings != null ? m.one_to_one_meetings : 0);
    $('[data-kpi="meetings_completed"]').text((m.meetings_completed || 0) + ' completed');
    $('[data-kpi="pending_referrals"]').text(m.pending_referrals != null ? m.pending_referrals : 0);
    $('[data-kpi="conversion_rate"]').text((m.referral_conversion_rate != null ? m.referral_conversion_rate : 0) + '%');
    $('[data-kpi="period_badge"]').text(payload.period_label || '');
  }

  $(function () {
    var root = document.getElementById('biznexDashboardRoot');
    if (!root) return;

    var bootstrap = readBootstrapData();
    var state = {
      period: (bootstrap && bootstrap.period) || '6m',
      metric: 'referrals_given',
      chart: bootstrap ? bootstrap.chart : null,
      loading: false,
    };

    if (state.chart) {
      renderChart(state.chart, state.metric);
    }

    var statsUrl = root.getAttribute('data-stats-url') || '/api/dashboard-stats/';
    var $periodButtons = $('.dash-period-btn');
    var $metricTabs = $('.dash-metric-tab');
    var $loader = $('#dashboardPeriodLoader');
    var $error = $('#dashboardPeriodError');

    $metricTabs.on('click', function () {
      var nextMetric = $(this).attr('data-metric');
      if (!nextMetric || !METRIC_META[nextMetric]) return;
      state.metric = nextMetric;
      $metricTabs.removeClass('is-active').attr('aria-pressed', 'false');
      $(this).addClass('is-active').attr('aria-pressed', 'true');
      renderChart(state.chart, state.metric);
    });

    $periodButtons.on('click', function () {
      var nextPeriod = $(this).attr('data-period');
      if (!nextPeriod || nextPeriod === state.period || state.loading) return;

      state.loading = true;
      $error.addClass('d-none').text('');
      $loader.removeClass('d-none');
      $periodButtons.prop('disabled', true);

      $.ajax({
        url: statsUrl,
        method: 'GET',
        data: { period: nextPeriod },
        headers: {
          Accept: 'application/json',
          'X-Requested-With': 'XMLHttpRequest',
        },
      })
        .done(function (payload) {
          if (!payload || !payload.success) {
            $error.removeClass('d-none').text('Unable to load dashboard analytics for the selected period.');
            return;
          }
          state.period = payload.period || nextPeriod;
          state.chart = payload.chart || state.chart;

          $periodButtons.removeClass('is-active').attr('aria-pressed', 'false');
          $periodButtons.filter('[data-period="' + state.period + '"]').addClass('is-active').attr('aria-pressed', 'true');

          updateCardsFromPayload(payload);
          renderChart(state.chart, state.metric);
        })
        .fail(function () {
          $error.removeClass('d-none').text('Could not load reporting period data. Please try again.');
        })
        .always(function () {
          state.loading = false;
          $loader.addClass('d-none');
          $periodButtons.prop('disabled', false);
        });
    });
  });
})(window, jQuery);
