import 'leaflet/dist/leaflet.css'

import { useEffect } from 'react'
import { CircleMarker, MapContainer, TileLayer, useMap, useMapEvents } from 'react-leaflet'

export type Position = { lat: number; lng: number }

const ahmedabad: Position = { lat: 23.0225, lng: 72.5714 }

function Picker({ position, onPick }: { position: Position | null; onPick: (position: Position) => void }) {
  const map = useMap()
  // wrap() keeps the longitude between -180 and 180 if the map is dragged around the world.
  useMapEvents({ click: (event) => onPick(event.latlng.wrap()) })
  useEffect(() => {
    if (position && !map.getBounds().contains(position)) map.setView(position, 16)
  }, [map, position])
  return (
    <button
      type="button"
      className="absolute bottom-6 left-2 z-[1000] rounded-lg border border-slate-400 bg-white px-3 py-2 text-sm font-semibold shadow-md transition hover:bg-brand-50"
      onClick={(event) => {
        event.stopPropagation()
        onPick(map.getCenter().wrap())
      }}
    >
      Put pin at map centre
    </button>
  )
}

/** Shows one pin. With `onPick`, a click or the centre button moves it. */
export default function ComplaintMap({ position, onPick }: {
  position: Position | null
  onPick?: (position: Position) => void
}) {
  return (
    <MapContainer
      center={position ?? ahmedabad}
      zoom={position ? 16 : 12}
      className="isolate h-80 w-full rounded-xl border border-slate-300"
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
        maxZoom={19}
      />
      {position && (
        <CircleMarker
          center={position}
          radius={10}
          pathOptions={{ color: '#ffffff', weight: 3, fillColor: '#b91c1c', fillOpacity: 1 }}
        />
      )}
      {onPick && <Picker position={position} onPick={onPick} />}
    </MapContainer>
  )
}
