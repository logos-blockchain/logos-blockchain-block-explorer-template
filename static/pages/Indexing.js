import { h } from 'preact';
import { toLocaleNum, toNumber } from '../lib/format.js';

const STEPS = {
    walk: 'Step 1 of 2: reading blocks from the node',
    store: 'Step 2 of 2: storing blocks',
};

/** Shown instead of the explorer while the initial sync to the node's tip runs. */
export default function IndexingPage({ status }) {
    const step = STEPS[status.phase];
    const done = toNumber(status.done);
    const total = toNumber(status.total);
    const percent = total > 0 ? Math.min(100, (done / total) * 100) : 0;
    const count = total > 0 ? `${toLocaleNum(done)} of ${toLocaleNum(total)} blocks` : `${toLocaleNum(done)} blocks`;

    return h(
        'main',
        { class: 'wrap' },
        h('h2', { class: 'section-label' }, 'Still indexing'),
        h(
            'div',
            { class: 'card indexing' },
            h('p', null, 'The explorer is loading the chain from the node and opens once every block is stored.'),
            h('p', { class: 'indexing-step' }, step ?? 'Connecting to the node…'),
            step &&
                h(
                    'div',
                    {
                        class: 'progress',
                        role: 'progressbar',
                        'aria-valuemin': 0,
                        'aria-valuemax': 100,
                        'aria-valuenow': Math.floor(percent),
                    },
                    h('div', { class: 'progress-fill', style: `width:${percent}%` }),
                ),
            step &&
                h(
                    'p',
                    { class: 'indexing-count' },
                    count,
                    total > 0 && h('span', { class: 'indexing-percent' }, `${Math.floor(percent)}%`),
                ),
            h('p', { class: 'indexing-note' }, 'This page updates by itself.'),
        ),
    );
}
