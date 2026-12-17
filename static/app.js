import { h, render, Fragment } from 'preact';
import { useEffect, useState } from 'preact/hooks';

import { API } from './lib/api.js';
import Router from './components/Router.js';
import HealthPill from './components/HealthPill.js';

import HomePage from './pages/Home.js';
import BlockDetailPage from './pages/BlockDetail.js';
import TransactionDetailPage from './pages/TransactionDetail.js';
import ChannelDetailPage from './pages/ChannelDetail.js';
import ReferenceSearchPage from './pages/ReferenceSearch.js';
import IndexingPage from './pages/Indexing.js';

const ROOT = document.getElementById('app');

//  Detect the Base Path from the HTML <base> tag.
//  If the tag is missing or equals "__BASE_PATH__", default to root "/".
const BASE_PATH = (() => {
    const baseHref = document.querySelector('base')?.getAttribute('href');
    if (!baseHref || baseHref === '__BASE_PATH__') return '/';

    return baseHref.endsWith('/') ? baseHref : `${baseHref}/`;
})();

function LoadingScreen() {
    return h('main', { class: 'wrap' }, h('p', null, 'Loading...'));
}

const SYNC_POLL_MS = 2000;
// Each route mounts its own AppShell, so a finished sync is remembered here and not asked for again.
let syncFinished = false;

/** The initial sync's status: undefined until known, the status while syncing, null once done. */
function useSyncStatus() {
    const [status, setStatus] = useState(syncFinished ? null : undefined);

    useEffect(() => {
        if (syncFinished) return;
        let cancelled = false;
        let timer;

        let seen = null; // the last syncing answer

        const poll = async () => {
            let next = null; // fail open: anything but a syncing answer shows the explorer
            try {
                const response = await fetch(API.SYNC_STATUS, { cache: 'no-cache' });
                if (!response.ok) throw new Error(`HTTP ${response.status}`);
                const body = await response.json();
                if (body?.syncing === true) next = body;
            } catch (err) {
                console.error('Sync status error:', err);
                next = seen; // a failed poll during the sync keeps the indexing page
            }
            seen = next;
            if (cancelled) return;
            if (next) {
                timer = setTimeout(poll, SYNC_POLL_MS);
            } else {
                syncFinished = true;
            }
            setStatus(next);
        };

        poll();
        return () => {
            cancelled = true;
            clearTimeout(timer);
        };
    }, []);

    return status;
}

function AppShell(props) {
    const sync = useSyncStatus();
    return h(
        Fragment,
        null,
        h('header', null, h('h1', null, 'λ Blockchain Block Explorer'), h(HealthPill, null)),
        sync === undefined ? h(LoadingScreen, null) : sync ? h(IndexingPage, { status: sync }) : props.children,
    );
}

const ROUTES = [
    {
        name: 'home',
        re: /^\/$/,
        view: () => h(AppShell, null, h(HomePage, null)),
    },
    {
        name: 'blockDetail',
        re: /^\/blocks\/([^/]+)$/,
        view: ({ parameters }) => {
            return h(AppShell, null, h(BlockDetailPage, { parameters }));
        },
    },
    {
        name: 'transactionDetail',
        re: /^\/transactions\/([^/]+)$/,
        view: ({ parameters }) => h(AppShell, null, h(TransactionDetailPage, { parameters })),
    },
    {
        name: 'noteSearch',
        re: /^\/notes\/([^/]+)$/,
        view: ({ parameters }) => h(AppShell, null, h(ReferenceSearchPage, { kind: 'note', parameters })),
    },
    {
        name: 'keySearch',
        re: /^\/keys\/([^/]+)$/,
        view: ({ parameters }) => h(AppShell, null, h(ReferenceSearchPage, { kind: 'public_key', parameters })),
    },
    {
        name: 'channelDetail',
        re: /^\/channels?\/([^/]+)$/,
        view: ({ parameters }) => h(AppShell, null, h(ChannelDetailPage, { parameters })),
    },
];

function AppRouter() {
    const wired = ROUTES.map((route) => ({
        re: route.re,
        view: route.view,
    }));

    // Pass the base prop to the Router so it knows where internal links start
    return h(Router, { routes: wired, base: BASE_PATH });
}

try {
    if (ROOT) {
        render(h(LoadingScreen, null), ROOT);
        render(h(AppRouter, null), ROOT);
    } else {
        console.error('Mount element #app not found.');
    }
} catch (err) {
    console.error('UI Error', err);
}
