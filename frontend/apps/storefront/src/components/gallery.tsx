"use client";

import Image from "next/image";
import { useState } from "react";

export function Gallery({ images, title }: { images: string[]; title: string }) {
  const [index, setIndex] = useState(0);
  const current = images[index];
  return (
    <div>
      <div className="relative aspect-square rounded-ui border border-border bg-white">
        {current ? (
          <Image src={current} alt={title} width={600} height={600} priority className="absolute inset-0 size-full object-contain p-6" />
        ) : (
          <p className="flex size-full items-center justify-center text-sm text-muted">Không có ảnh</p>
        )}
      </div>
      {images.length > 1 ? (
        <ul className="mt-3 flex gap-2 overflow-x-auto pb-1">
          {images.map((url, i) => (
            <li key={url}>
              <button
                type="button"
                onClick={() => setIndex(i)}
                aria-label={`Ảnh ${i + 1}`}
                aria-current={i === index}
                className={`block size-16 rounded-ui border bg-white p-1 ${i === index ? "border-accent" : "border-border"}`}
              >
                <Image src={url} alt="" width={64} height={64} className="size-full object-contain" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
