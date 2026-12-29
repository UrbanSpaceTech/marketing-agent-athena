/** UrbanSpace's own social pages, in the order they are shown. */
export const PLATFORMS = ["instagram", "facebook", "linkedin"] as const;

export const PLATFORM_NAMES: Record<string, string> = {
  instagram: "Instagram", facebook: "Facebook", linkedin: "LinkedIn",
};

/** Tag colour per platform. */
export const PLATFORM_TONES: Record<string, string> = {
  instagram: "violet", facebook: "blue", linkedin: "teal",
};
