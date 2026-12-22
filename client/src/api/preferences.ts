import { apiFetch } from './client'
import type { Feature } from './recipes'

// Mirrors TagGroup / PreferenceOptions in backend/app/schemas/preferences.py
export interface TagGroup {
  name: string
  tags: string[]
}

// Mirrors FeatureWeightOptions: what a feature-weight slider needs.
export interface FeatureWeightOptions {
  defaults: Record<Feature, number>
  min: number
  max: number
}

export interface PreferenceOptions {
  dietary_restrictions: string[]
  tag_groups: TagGroup[]
  feature_weights: FeatureWeightOptions
}

// Mirrors PreferencesRead in backend/app/schemas/preferences.py
export interface Preferences {
  dietary_restrictions: string[]
  tag_weights: Record<string, number>
  // Defaults included. Learned from "I made this", or set by hand (setFeatureWeight).
  feature_weights: Record<Feature, number>
}

// Weight saved when a user picks a tag they like. Weights go from -1 to 1;
// starting at 0.5 leaves room for ratings to push it up or down later.
export const LIKED_TAG_WEIGHT = 0.5

export function getPreferenceOptions() {
  return apiFetch<PreferenceOptions>('/preferences/options')
}

export function getPreferences() {
  return apiFetch<Preferences>('/me/preferences')
}

/** Replaces the user's whole list. Send [] to clear it. */
export function setDietaryRestrictions(restrictions: string[]) {
  return apiFetch<{ restrictions: string[] }>('/me/preferences/dietary-restrictions', {
    method: 'PUT',
    body: { restrictions },
  })
}

export function setTagWeight(tag: string, weight: number) {
  return apiFetch<{ tag: string; weight: number }>(`/me/preferences/tags/${encodeURIComponent(tag)}`, {
    method: 'PUT',
    body: { weight },
  })
}

export function deleteTagWeight(tag: string) {
  return apiFetch<void>(`/me/preferences/tags/${encodeURIComponent(tag)}`, { method: 'DELETE' })
}

/** Sets how much one factor matters, by hand. Learning carries on from this value. */
export function setFeatureWeight(feature: Feature, weight: number) {
  return apiFetch<{ feature: Feature; weight: number; default: number }>(
    `/me/preferences/feature-weights/${feature}`,
    { method: 'PUT', body: { weight } },
  )
}

/** Puts one factor back to its default. */
export function resetFeatureWeight(feature: Feature) {
  return apiFetch<void>(`/me/preferences/feature-weights/${feature}`, { method: 'DELETE' })
}

/** Forgets everything learned from cooking: every factor goes back to its default. */
export function resetFeatureWeights() {
  return apiFetch<void>('/me/preferences/feature-weights', { method: 'DELETE' })
}

/** Forgets liked tags and everything learned about the user's taste. Keeps diet and ratings. */
export function resetTastes() {
  return apiFetch<void>('/me/preferences/tastes', { method: 'DELETE' })
}

/** Tags the user likes (positive weight), e.g. to pre-select them in <TagPicker>. */
export function likedTags(preferences: Preferences): Set<string> {
  return new Set(
    Object.entries(preferences.tag_weights)
      .filter(([, weight]) => weight > 0)
      .map(([tag]) => tag),
  )
}

/**
 * Saves a <TagPicker> selection: newly picked tags are liked, unpicked ones are removed.
 * Tags in both sets are left alone, so weights learned from ratings aren't overwritten.
 */
export async function saveLikedTags(before: Set<string>, after: Set<string>) {
  const added = [...after].filter((tag) => !before.has(tag))
  const removed = [...before].filter((tag) => !after.has(tag))
  await Promise.all([
    ...added.map((tag) => setTagWeight(tag, LIKED_TAG_WEIGHT)),
    ...removed.map((tag) => deleteTagWeight(tag)),
  ])
}
