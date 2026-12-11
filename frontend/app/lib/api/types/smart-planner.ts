/* tslint:disable */

/**
/* This file was automatically generated from pydantic models by running pydantic2ts.
/* Do not modify it by hand - just update the pydantic models and then re-run the script
*/

export interface PlanDayPatch {
  recipeId?: string | null;
  locked?: boolean | null;
  note?: string | null;
}
export interface PlanGenerateRequest {
  from: string;
  to: string;
  filters?: PlannerFilters | null;
  seed?: number | null;
}
export interface PlannerFilters {
  cuisine?: string[];
  mood?: string[];
  flavor?: string[];
  efforts?: ("fast" | "normal" | "elaborate")[];
  favoritesOnly?: boolean;
}
export interface PlanRange {
  from: string;
  to: string;
}
export interface PlanDayOut {
  groupId: string;
  householdId: string;
  date: string;
  kind: "cook" | "leftovers" | "convenience" | "eat_out" | "takeout" | "delivery" | "nobody_home" | "no_match";
  recipeId: string | null;
  cookedOn: string | null;
  portions: number;
  recipeScale: number | null;
  convenienceItemId: string | null;
  convenienceUnits: number;
  consumed: boolean;
  locked: boolean;
  source: "generated" | "manual";
  mealplanEntryId: number | null;
  seed: number;
  flags: string[];
  id: string;
  recipe: RecipeSummary | null;
  note: string;
  membersHome: string[];
  convenienceItemName: string | null;
  label: string;
}
export interface RecipeSummary {
  id: string;
  userId: string;
  householdId: string;
  groupId: string;
  name: string;
  slug: string;
  image: string | null;
  recipeServings: number;
  recipeYieldQuantity: number;
  recipeYield: string | null;
  totalTime: string | null;
  prepTime: string | null;
  performTime: string | null;
  totalTimeSeconds: number | null;
  prepTimeSeconds: number | null;
  performTimeSeconds: number | null;
  description: string | null;
  recipeCategory: CategoryOut[];
  tags: TagOut[];
  tools: ToolOut[];
  rating: number | null;
  orgURL: string | null;
  dateAdded: string | null;
  dateUpdated: string | null;
  createdAt: string | null;
  updatedAt: string | null;
}
export interface CategoryOut {
  id: string;
  groupId: string;
  name: string;
  slug: string;
  recipeCount: number;
}
export interface TagOut {
  id: string;
  groupId: string;
  name: string;
  slug: string;
  recipeCount: number;
}
export interface ToolOut {
  id: string;
  groupId: string;
  name: string;
  slug: string;
  recipeCount: number;
  householdsWithTool: string[];
}
export interface PlannerAttendanceExceptionCreate {
  memberId: string;
  dateFrom: string;
  dateTo: string;
  home?: boolean;
}
export interface PlannerAttendanceExceptionOut {
  groupId: string;
  householdId: string;
  memberId: string;
  dateFrom: string;
  dateTo: string;
  home: boolean;
  id: string;
}
export interface PlannerAttendancePatternCreate {
  memberId: string;
  weekday: number;
  home?: boolean;
}
export interface PlannerAttendancePatternOut {
  groupId: string;
  householdId: string;
  memberId: string;
  weekday: number;
  home: boolean;
  id: string;
}
export interface PlannerConvenienceAdjust {
  delta: number;
}
export interface PlannerConvenienceItemCreate {
  name: string;
  brand?: string;
  feeds?: number;
  stock?: number;
  minStock?: number;
}
export interface PlannerConvenienceItemOut {
  groupId: string;
  householdId: string;
  name: string;
  brand: string;
  feeds: number;
  stock: number;
  minStock: number;
  id: string;
}
export interface PlannerDayOverrideCreate {
  date: string;
  kind: "lazy" | "eat_out" | "takeout" | "delivery" | "cook";
  note?: string;
}
export interface PlannerDayOverrideOut {
  groupId: string;
  householdId: string;
  date: string;
  kind: "lazy" | "eat_out" | "takeout" | "delivery" | "cook";
  note: string;
  id: string;
}
export interface PlannerEatOutRuleCreate {
  kind: "eat_out" | "takeout" | "delivery";
  rrule: string;
  startDate: string;
  endDate?: string | null;
  active?: boolean;
  label?: string;
}
export interface PlannerEatOutRuleOut {
  groupId: string;
  householdId: string;
  kind: "eat_out" | "takeout" | "delivery";
  rrule: string;
  startDate: string;
  endDate: string | null;
  active: boolean;
  label: string;
  id: string;
}
export interface PlannerHouseholdSettingsCreate {
  defaultHorizonWeeks?: number;
  varietyWindowDays?: number;
  maxBatchDays?: number;
  effortByWeekday?: {
    [k: string]: ("fast" | "normal" | "elaborate")[];
  };
  aiMoodEnabled?: boolean;
  shoppingListId?: string | null;
}
export interface PlannerHouseholdSettingsOut {
  groupId: string;
  householdId: string;
  defaultHorizonWeeks: number;
  varietyWindowDays: number;
  maxBatchDays: number;
  effortByWeekday: {
    [k: string]: ("fast" | "normal" | "elaborate")[];
  };
  aiMoodEnabled: boolean;
  shoppingListId: string | null;
  id: string;
}
export interface PlannerMemberCreate {
  name: string;
  userId?: string | null;
  portionFactor?: number;
  active?: boolean;
}
export interface PlannerMemberDetail {
  groupId: string;
  householdId: string;
  name: string;
  userId: string | null;
  portionFactor: number;
  active: boolean;
  id: string;
  preferences: PlannerPreferenceItem[];
}
export interface PlannerPreferenceItem {
  tagId: string;
  level: "love" | "like" | "dislike" | "never";
}
export interface PlannerMemberOut {
  groupId: string;
  householdId: string;
  name: string;
  userId: string | null;
  portionFactor: number;
  active: boolean;
  id: string;
}
export interface PlannerMoodPeriodCreate {
  dateFrom: string;
  dateTo: string;
  moodTagIds?: string[];
  aiPrompt?: string | null;
}
export interface PlannerMoodPeriodOut {
  groupId: string;
  householdId: string;
  dateFrom: string;
  dateTo: string;
  moodTagIds: string[] | null;
  aiPrompt: string | null;
  aiRanking: string[] | null;
  id: string;
  aiFallback: boolean;
}
export interface PlannerRecipeProfileCreate {
  recipeId: string;
  effortOverride?: ("fast" | "normal" | "elaborate") | null;
  keepsDays?: number;
  batchFriendly?: boolean;
}
export interface PlannerRecipeProfileOut {
  groupId: string;
  recipeId: string;
  effortOverride: ("fast" | "normal" | "elaborate") | null;
  keepsDays: number;
  batchFriendly: boolean;
  id: string;
}
export interface PlannerTagDimensionCreate {
  tagId: string;
  dimension: "cuisine" | "mood" | "flavor";
}
export interface PlannerTagDimensionOut {
  groupId: string;
  tagId: string;
  dimension: "cuisine" | "mood" | "flavor";
  id: string;
}
