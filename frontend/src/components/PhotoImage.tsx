import { useEffect, useState } from "react";

import { fetchPhotoBlob } from "../services/resources";
import type { Photo } from "../types/api";

interface PhotoImageProps {
  photo: Photo;
  alt: string;
  className?: string;
}

export function PhotoImage({ photo, alt, className }: PhotoImageProps) {
  const [src, setSrc] = useState<string | null>(photo.url);
  const [fallbackTried, setFallbackTried] = useState(false);

  useEffect(() => {
    setSrc(photo.url);
    setFallbackTried(false);
  }, [photo.id, photo.url]);

  useEffect(() => {
    if (!src?.startsWith("blob:")) return;
    return () => URL.revokeObjectURL(src);
  }, [src]);

  useEffect(() => {
    if (photo.url) return;
    let active = true;
    let objectUrl: string | null = null;
    fetchPhotoBlob(photo.id)
      .then((blob) => {
        if (!active) return;
        objectUrl = URL.createObjectURL(blob);
        setSrc(objectUrl);
      })
      .catch(() => {
        if (active) setSrc(null);
      });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [photo.id, photo.url]);

  const handleError = async () => {
    if (fallbackTried) {
      setSrc(null);
      return;
    }
    setFallbackTried(true);
    try {
      const blob = await fetchPhotoBlob(photo.id);
      setSrc(URL.createObjectURL(blob));
    } catch {
      setSrc(null);
    }
  };

  if (!src) {
    return (
      <div className={`photo-unavailable ${className ?? ""}`}>
        Photo unavailable
      </div>
    );
  }

  return (
    <img
      className={className}
      src={src}
      alt={alt}
      loading="lazy"
      onError={() => {
        void handleError();
      }}
    />
  );
}
