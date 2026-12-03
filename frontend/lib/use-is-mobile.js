import { useWindowDimensions } from "react-native";

// di bawah lebar ini (ponsel, tablet tegak) menu samping disembunyikan dan dibuka lewat tombol menu di bilah atas
export const MOBILE_MAX = 768;

export function useIsMobile() {
  return useWindowDimensions().width < MOBILE_MAX;
}
