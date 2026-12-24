import { useWindowDimensions } from "react-native";

export const MOBILE_MAX = 768;

export function useIsMobile() {
  return useWindowDimensions().width < MOBILE_MAX;
}
