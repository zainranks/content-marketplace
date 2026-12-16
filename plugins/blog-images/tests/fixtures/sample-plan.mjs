// A valid plan for the fixture kit; tests override fields to break it.
export function samplePlan(overrides = {}) {
  return {
    article: { slug: 'test-article', title: 'Test Article' },
    featured: { headline: 'Learn the Quran at Home', highlight: 'Quran', scene: 'an open book', alt: 'An open book' },
    inline: [{ id: 'step-one', after_heading: 'Step one', purpose: 'explain', scene: 'hero waves',
      characters: ['hero'], alt: 'Hero waving' }],
    ...overrides,
  };
}
