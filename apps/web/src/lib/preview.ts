import previewPlans from '../fixtures/preview-plans.json';

/**
 * Static preview mode is for hosting the interface on GitHub Pages, where no
 * backend exists. It is enabled only by the Pages build (VITE_STATIC_PREVIEW=true).
 * Plans are a copy of apps/api/esa/plans.py; every other API call is refused.
 */
export const STATIC_PREVIEW = import.meta.env.VITE_STATIC_PREVIEW === 'true';

export const PREVIEW_PLANS = previewPlans;

export const PREVIEW_UNAVAILABLE_MESSAGE =
  'This is a static preview. The live backend is not hosted here.';

/** React Router basename derived from Vite's base ('/' becomes an empty string). */
export const ROUTER_BASENAME = import.meta.env.BASE_URL.replace(/\/$/, '');
