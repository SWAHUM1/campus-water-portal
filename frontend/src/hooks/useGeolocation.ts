import { useCallback, useState } from "react";

export interface GeoPosition {
  latitude: number;
  longitude: number;
  accuracy: number;
}

interface GeoState {
  status: "idle" | "locating" | "success" | "error";
  position: GeoPosition | null;
  error: string | null;
}

export function useGeolocation() {
  const [state, setState] = useState<GeoState>({
    status: "idle",
    position: null,
    error: null,
  });

  const request = useCallback((): Promise<GeoPosition | null> => {
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      setState({
        status: "error",
        position: null,
        error: "Geolocation is not available in this browser.",
      });
      return Promise.resolve(null);
    }

    setState({ status: "locating", position: null, error: null });
    return new Promise((resolve) => {
      navigator.geolocation.getCurrentPosition(
        (result) => {
          const position = {
            latitude: result.coords.latitude,
            longitude: result.coords.longitude,
            accuracy: result.coords.accuracy,
          };
          setState({ status: "success", position, error: null });
          resolve(position);
        },
        (error) => {
          const message =
            error.code === error.PERMISSION_DENIED
              ? "Location permission was denied. Select the asset location on the map instead."
              : "Your location could not be read. Select the asset location on the map instead.";
          setState({ status: "error", position: null, error: message });
          resolve(null);
        },
        { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 },
      );
    });
  }, []);

  return { ...state, request };
}
