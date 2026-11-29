(() => {
  const memberModeOptions = [...document.querySelectorAll('input[name="member_mode"]')];
  if (memberModeOptions.length) {
    const existingPanel = document.querySelector('#existing-member-panel');
    const customPanel = document.querySelector('#custom-member-panel');
    const customMemberList = document.querySelector('#custom-member-list');
    const customNamesInput = document.querySelector('#custom_names');
    const addCustomMemberButton = document.querySelector('#add-custom-member');

    const syncCustomNames = () => {
      const names = [...customMemberList.querySelectorAll('.custom-member-name')]
        .map(input => input.value.trim())
        .filter(Boolean);
      customNamesInput.value = names.join('\n');
    };

    const updateRemoveButtons = () => {
      const rows = [...customMemberList.querySelectorAll('.custom-member-row')];
      rows.forEach(row => {
        row.querySelector('.custom-member-remove').hidden = rows.length === 1;
      });
    };

    addCustomMemberButton.addEventListener('click', () => {
      const row = document.createElement('div');
      row.className = 'custom-member-row';
      row.innerHTML = '<input class="form-control custom-member-name" maxlength="80" placeholder="Enter member name" aria-label="Member name"><button type="button" class="custom-member-remove" aria-label="Remove member" title="Remove member">×</button>';
      customMemberList.append(row);
      row.querySelector('input').focus();
      updateRemoveButtons();
    });

    customMemberList.addEventListener('input', syncCustomNames);
    customMemberList.addEventListener('click', event => {
      const removeButton = event.target.closest('.custom-member-remove');
      if (!removeButton) return;
      removeButton.closest('.custom-member-row').remove();
      updateRemoveButtons();
      syncCustomNames();
    });

    const updateMemberMode = () => {
      const custom = document.querySelector('input[name="member_mode"]:checked')?.value === 'custom';
      existingPanel.classList.toggle('active', !custom);
      customPanel.classList.toggle('active', custom);
      existingPanel.querySelectorAll('input').forEach(input => { input.disabled = custom; });
      customPanel.querySelectorAll('input, textarea, button').forEach(input => { input.disabled = !custom; });
      if (custom) syncCustomNames();
    };
    memberModeOptions.forEach(option => option.addEventListener('change', updateMemberMode));
    updateRemoveButtons();
    updateMemberMode();
  }

  const debtGraphData = document.querySelector('#debt-graph-data');
  if (debtGraphData) renderDebtGraph(JSON.parse(debtGraphData.textContent), document.querySelector('#debt-graph-svg'), true);

  const settlementPlanGraphData = document.querySelector('#settlement-plan-graph-data');
  if (settlementPlanGraphData) {
    const data = JSON.parse(settlementPlanGraphData.textContent);
    document.querySelectorAll('[data-settlement-plan-graph]').forEach(svg => {
      const edges = data.plans[svg.dataset.settlementPlanGraph];
      if (edges) renderDebtGraph({ nodes: data.nodes, edges }, svg, false);
    });
  }

  const expenseForm = document.querySelector('#expense-form');
  if (expenseForm) {
    const methodSelect = document.querySelector('#split_method');
    const panels = [...document.querySelectorAll('[data-split-panel]')];
    const memberData = JSON.parse(expenseForm.dataset.members || '[]');
    const participantBoxes = [...expenseForm.querySelectorAll('input[name="participants"]')];

    const updatePanels = () => {
      panels.forEach(panel => {
        const active = panel.dataset.splitPanel === methodSelect.value;
        panel.classList.toggle('active', active);
        panel.querySelectorAll('input').forEach(input => { input.disabled = !active; });
        if (active && panel.dataset.splitPanel !== 'item') {
          panel.querySelectorAll('[data-share-member]').forEach(row => {
            const checked = participantBoxes.some(box => box.value === row.dataset.shareMember && box.checked);
            row.hidden = !checked;
          });
        }
      });
    };
    methodSelect.addEventListener('change', updatePanels);
    participantBoxes.forEach(box => box.addEventListener('change', updatePanels));
    updatePanels();

    const updateTotal = () => {
      const subtotal = Number(document.querySelector('#subtotal').value || 0);
      const tax = Number(document.querySelector('#tax').value || 0);
      const discount = Number(document.querySelector('#discount').value || 0);
      document.querySelector('#bill-total').textContent =
        `₹${Math.max(0, subtotal + tax - discount).toLocaleString('en-IN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
    };
    ['subtotal', 'tax', 'discount'].forEach(id => document.querySelector(`#${id}`).addEventListener('input', updateTotal));

    const scanReceiptButton = document.querySelector('#scan-receipt');
    if (scanReceiptButton) {
      scanReceiptButton.addEventListener('click', async () => {
        const receipt = document.querySelector('#receipt-upload').files[0];
        const status = document.querySelector('#receipt-scan-status');
        const ocrText = document.querySelector('#receipt-ocr-text');
        if (!receipt) {
          status.textContent = 'Choose a JPEG, PNG, or WebP receipt image first.';
          return;
        }

        const payload = new FormData();
        payload.append('receipt', receipt);
        scanReceiptButton.disabled = true;
        status.textContent = 'Scanning on this computer…';
        try {
          const response = await fetch(expenseForm.dataset.receiptScanUrl, {
            method: 'POST',
            body: payload
          });
          const result = await response.json();
          if (!response.ok) throw new Error(result.error || 'Receipt scanning failed.');

          if (result.suggested_title && !document.querySelector('#title').value) {
            document.querySelector('#title').value = result.suggested_title;
          }
          if (result.suggested_amount) {
            document.querySelector('#subtotal').value = result.suggested_amount;
            updateTotal();
            status.textContent = `Suggested total: ₹${result.suggested_amount}. It was added to Subtotal; review tax, discount, and the final bill.`;
          } else {
            status.textContent = 'Text scanned, but no confident total was detected. Enter the amount manually.';
          }
          ocrText.textContent = result.text;
          ocrText.hidden = false;
        } catch (error) {
          status.textContent = error.message;
        } finally {
          scanReceiptButton.disabled = false;
        }
      });
    }

    const itemList = document.querySelector('#item-list');
    const addItem = () => {
      const row = document.createElement('div');
      row.className = 'item-row';
      row.innerHTML = `<div class="item-row-top"><input class="form-control item-name" maxlength="120" placeholder="Food item" required><input class="form-control item-price" type="number" min="0" step="0.01" placeholder="Price ₹" required><button type="button" class="item-remove" aria-label="Remove item">×</button></div><div class="item-participants">${memberData.map(member => `<label><input type="checkbox" value="${member.id}"> ${escapeText(member.name)}</label>`).join('')}</div>`;
      itemList.append(row);
    };
    document.querySelector('#add-item').addEventListener('click', addItem);
    itemList.addEventListener('click', event => {
      if (event.target.closest('.item-remove')) event.target.closest('.item-row').remove();
    });
    expenseForm.addEventListener('submit', event => {
      if (methodSelect.value === 'item') {
        const items = [...itemList.querySelectorAll('.item-row')].map(row => ({
          name: row.querySelector('.item-name').value.trim(),
          price: row.querySelector('.item-price').value,
          participants: [...row.querySelectorAll('.item-participants input:checked')].map(input => Number(input.value))
        }));
        document.querySelector('#items-json').value = JSON.stringify(items);
        if (!items.length || items.some(item => !item.name || !item.price || !item.participants.length)) {
          event.preventDefault();
          window.alert('Add at least one food item and choose who shared every item.');
        }
      }
    });
  }

  document.querySelectorAll('form[data-confirm]').forEach(form => {
    form.addEventListener('submit', event => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });

  const chartData = document.querySelector('#analytics-data');
  if (chartData && window.Chart) {
    const data = JSON.parse(chartData.textContent);
    const palette = ['#147d62', '#78b99a', '#b9dec8', '#9577c2', '#e3b46f', '#df8769', '#77a5b7'];
    const monthCanvas = document.querySelector('#monthly-chart');
    new Chart(monthCanvas, {
      type: 'bar',
      data: { labels: Object.keys(data.months), datasets: [{ data: Object.values(data.months).map(value => value / 100), backgroundColor: '#76b99a', borderRadius: 6, maxBarThickness: 38 }] },
      options: { maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { callback: value => `₹${value}` }, grid: { color: '#edf1ee' } }, x: { grid: { display: false } } } }
    });
    new Chart(document.querySelector('#category-chart'), {
      type: 'doughnut',
      data: { labels: Object.keys(data.categories), datasets: [{ data: Object.values(data.categories).map(value => value / 100), backgroundColor: palette, borderWidth: 0, hoverOffset: 4 }] },
      options: { maintainAspectRatio: false, cutout: '68%', plugins: { legend: { position: 'bottom', labels: { usePointStyle: true, boxWidth: 7, padding: 14, font: { size: 10 } } } } }
    });
  }

  function escapeText(text) {
    const element = document.createElement('span');
    element.textContent = text;
    return element.innerHTML;
  }

  function renderDebtGraph(data, svg, includeDetails) {
    const namespace = 'http://www.w3.org/2000/svg';
    const nodes = data.nodes;
    const edges = data.edges;
    const width = Math.max(320, Math.round(svg.parentElement.clientWidth || 740));
    const radius = nodes.length > 1 ? Math.min(Math.max(130, nodes.length * 32), Math.max(100, (width - 150) / 2)) : 0;
    const height = Math.max(420, radius * 2 + 170);
    const centerX = width / 2;
    const centerY = radius + 80;
    const positions = new Map();
    const nodesById = new Map(nodes.map(node => [node.id, node]));
    const markerId = `${svg.id}-arrowhead`;

    svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
    svg.setAttribute('width', width);
    svg.setAttribute('height', height);

    const createSvgElement = (tag, attributes) => {
      const element = document.createElementNS(namespace, tag);
      Object.entries(attributes).forEach(([name, value]) => element.setAttribute(name, value));
      return element;
    };

    const defs = createSvgElement('defs', {});
    const marker = createSvgElement('marker', {
      id: markerId,
      markerWidth: 10,
      markerHeight: 8,
      refX: 9,
      refY: 4,
      orient: 'auto',
      markerUnits: 'strokeWidth'
    });
    marker.append(createSvgElement('path', { d: 'M 0 0 L 10 4 L 0 8 z', fill: '#438b6d' }));
    defs.append(marker);
    svg.append(defs);

    nodes.forEach((node, index) => {
      const angle = nodes.length > 1 ? -Math.PI / 2 + (2 * Math.PI * index) / nodes.length : 0;
      positions.set(node.id, {
        x: centerX + radius * Math.cos(angle),
        y: centerY + radius * Math.sin(angle)
      });
    });

    edges.forEach(edge => {
      const from = positions.get(edge.from);
      const to = positions.get(edge.to);
      const fromNode = nodesById.get(edge.from);
      const toNode = nodesById.get(edge.to);
      if (!from || !to || !fromNode || !toNode) return;
      const dx = to.x - from.x;
      const dy = to.y - from.y;
      const distance = Math.hypot(dx, dy);
      const unitX = dx / distance;
      const unitY = dy / distance;
      const startX = from.x + unitX * 35;
      const startY = from.y + unitY * 35;
      const endX = to.x - unitX * 38;
      const endY = to.y - unitY * 38;
      const line = createSvgElement('line', {
        x1: startX,
        y1: startY,
        x2: endX,
        y2: endY,
        stroke: '#72ae91',
        'stroke-width': 2,
        'marker-end': `url(#${markerId})`
      });
      const title = createSvgElement('title', {});
      title.textContent = `${fromNode.name} pays ${toNode.name}: ${formatGraphMoney(edge.amount_paise)}`;
      line.append(title);
      svg.append(line);
    });

    nodes.forEach(node => {
      const position = positions.get(node.id);
      const balance = node.balance_paise;
      const fill = balance < 0 ? '#fff0eb' : balance > 0 ? '#eaf5ef' : '#f2f4f3';
      const stroke = balance < 0 ? '#d58265' : balance > 0 ? '#2a8b68' : '#9ba79f';
      const status = balance < 0 ? 'owes' : balance > 0 ? 'gets back' : 'settled';
      const group = createSvgElement('g', {
        class: 'debt-graph-node',
        transform: `translate(${position.x} ${position.y})`
      });
      const title = createSvgElement('title', {});
      title.textContent = `${node.name}: ${status} ${formatGraphMoney(Math.abs(balance))}`;
      group.append(title);
      group.append(createSvgElement('circle', {
        r: 32,
        fill,
        stroke,
        'stroke-width': 2
      }));

      const initial = createSvgElement('text', {
        y: 1,
        class: 'debt-graph-initial',
        'text-anchor': 'middle',
        'dominant-baseline': 'middle'
      });
      initial.textContent = node.name.slice(0, 1).toUpperCase();
      group.append(initial);
      svg.append(group);

      const name = createSvgElement('text', {
        x: position.x,
        y: position.y + 49,
        class: 'debt-graph-name',
        'text-anchor': 'middle'
      });
      name.textContent = node.name.length > 18 ? `${node.name.slice(0, 17)}…` : node.name;
      svg.append(name);

      const amount = createSvgElement('text', {
        x: position.x,
        y: position.y + 65,
        class: 'debt-graph-balance',
        'text-anchor': 'middle'
      });
      amount.textContent = formatGraphMoney(Math.abs(balance));
      svg.append(amount);
    });

    if (edges.length === 0) {
      const status = createSvgElement('text', {
        x: centerX,
        y: 28,
        class: 'debt-graph-empty',
        'text-anchor': 'middle'
      });
      status.textContent = 'All balances are settled';
      svg.append(status);
    }

    if (!includeDetails) return;

    const balances = document.querySelector('#debt-graph-balances');
    nodes.forEach(node => {
      const card = document.createElement('div');
      card.className = 'debt-graph-balance-card';

      const name = document.createElement('strong');
      name.textContent = node.name;

      const status = document.createElement('span');
      status.className = `debt-graph-balance-status ${node.balance_paise < 0 ? 'debtor' : node.balance_paise > 0 ? 'creditor' : 'settled'}`;
      status.textContent = node.balance_paise < 0 ? 'Owes' : node.balance_paise > 0 ? 'Gets back' : 'Settled';

      const amount = document.createElement('span');
      amount.className = 'debt-graph-balance-amount';
      amount.textContent = formatGraphMoney(Math.abs(node.balance_paise));

      card.append(name, status, amount);
      balances.append(card);
    });

    const transfers = document.querySelector('#debt-graph-transfers');
    if (edges.length === 0) {
      const empty = document.createElement('li');
      empty.className = 'debt-transfer-empty';
      empty.textContent = 'Everyone is settled up.';
      transfers.append(empty);
      return;
    }

    edges.forEach(edge => {
      const from = nodesById.get(edge.from);
      const to = nodesById.get(edge.to);
      if (!from || !to) return;

      const item = document.createElement('li');
      item.className = 'debt-transfer-row';

      const route = document.createElement('span');
      route.className = 'debt-transfer-route';
      route.textContent = `${from.name} pays ${to.name}`;

      const amount = document.createElement('strong');
      amount.className = 'debt-transfer-amount';
      amount.textContent = formatGraphMoney(edge.amount_paise);

      item.append(route, amount);
      transfers.append(item);
    });
  }

  function formatGraphMoney(amountPaise) {
    return new Intl.NumberFormat('en-IN', {
      style: 'currency',
      currency: 'INR',
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    }).format(amountPaise / 100);
  }
})();
