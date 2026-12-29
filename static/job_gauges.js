// Fills the gauges at the top of the Jobs page.
(function () {
    'use strict';

    const root = document.getElementById('jobGauges');
    if (!root) return;

    const number = value => Number(value).toLocaleString();
    const plural = (count, word) => `${number(count)} ${word}${count === 1 ? '' : 's'}`;

    function setText(name, text) {
        root.querySelector(`[data-text="${name}"]`).textContent = text;
    }

    function setGauge(name, percent, detail) {
        const gauge = root.querySelector(`[data-gauge="${name}"]`);
        const known = percent !== null && percent !== undefined;
        gauge.querySelector('.gauge-value').textContent = known ? `${percent}%` : '–';
        // The arc is 100 units long, so the dash length is the percentage.
        const filled = known ? Math.min(percent, 100) : 0;
        gauge.querySelector('.gauge-fill').style.strokeDasharray = `${filled} 100`;
        gauge.classList.toggle('gauge-empty', filled === 0);
        gauge.setAttribute(
            'aria-label',
            `${gauge.dataset.label}: ${known ? percent + '%' : 'not available'}`
        );
        if (detail !== undefined) setText(name, detail);
    }

    function show(data) {
        const { cluster, queue, usage } = data;
        if (cluster) {
            const offline = cluster.offline ? `, ${number(cluster.offline)} offline` : '';
            setGauge('cluster', cluster.percent,
                `${number(cluster.used)} of ${number(cluster.usable)} processors in use${offline}`);
        } else {
            setGauge('cluster', null, 'Cluster status is not available');
        }

        setText('running', queue ? number(queue.running) : '–');
        setText('waiting', queue ? number(queue.waiting) : '–');
        setText('queue', !queue ? 'Queue is not available'
            : queue.waiting_arrays ? `Waiting includes ${plural(queue.waiting_arrays, 'job array')}` : 'Right now');

        if (!usage) {
            setGauge('cpu', null);
            setGauge('memory', null);
            setText('efficiency', 'Job history is not available');
            setGauge('success', null, 'Job history is not available');
            return;
        }
        setGauge('cpu', usage.cpu.percent);
        setGauge('memory', usage.memory.percent);
        setText('efficiency', usage.cpu.jobs
            ? `Share of what ${plural(usage.cpu.jobs, 'completed job')} asked for`
            : 'No completed jobs to measure yet');
        const { success } = usage;
        const cancelled = success.cancelled ? `, ${number(success.cancelled)} cancelled` : '';
        setGauge('success', success.percent,
            success.percent === null ? 'No finished jobs yet'
                : `${number(success.completed)} completed, ${number(success.failed)} failed${cancelled}`);
    }

    fetch(root.dataset.url)
        .then(response => {
            if (!response.ok) throw new Error(`HTTP ${response.status}`);
            return response.json();
        })
        .then(show)
        .catch(error => {
            console.error('Error loading job gauges:', error);
            show({});
        })
        .finally(() => root.setAttribute('aria-busy', 'false'));
})();
