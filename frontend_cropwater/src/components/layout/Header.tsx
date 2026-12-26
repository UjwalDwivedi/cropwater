import { Link } from "@tanstack/react-router";
import { Database, Map as MapIcon, Menu, Moon, Sun, ChartColumn, BookOpen, Activity } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Tip } from "@/components/common/InfoTip";
import { useTheme } from "@/hooks/use-theme";
import { USING_STATIC_DEMO } from "@/lib/api";
import { LogoMark } from "./Logo";

const NAV = [
  { to: "/", label: "Map", icon: MapIcon },
  { to: "/command-area", label: "Command area", icon: ChartColumn },
  { to: "/methodology", label: "Methodology", icon: BookOpen },
  { to: "/status", label: "Pipeline", icon: Activity },
] as const;

export function Header() {
  const { theme, toggle } = useTheme();
  return (
    <header className="sticky top-0 z-40 flex h-14 shrink-0 items-center gap-3 border-b bg-card px-3 sm:px-4">
      <Link to="/" className="flex shrink-0 items-center gap-2 rounded-md" aria-label="CropWater home">
        <LogoMark />
        <span className="flex flex-col leading-none">
          <span className="text-[15px] font-semibold tracking-tight">CropWater</span>
          <span className="hidden text-[11px] text-muted-foreground xl:block">
            Crop, stress and irrigation intelligence from space
          </span>
        </span>
      </Link>

      <nav aria-label="Main" className="ml-4 hidden items-center gap-1 md:flex">
        {NAV.map((item) => (
          <Link
            key={item.to}
            to={item.to}
            activeOptions={{ exact: item.to === "/", includeSearch: false }}
            className="flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
            activeProps={{ className: "bg-primary-soft !text-foreground" }}
          >
            <item.icon className="size-4" />
            {item.label}
          </Link>
        ))}
      </nav>

      <div className="ml-auto flex items-center gap-1.5">
        {USING_STATIC_DEMO ? (
          <Tip label="This demo reads bundled Rabi 2021–22 JSON assets. No Earth Engine or backend call runs at runtime.">
            <button
              type="button"
              className="hidden items-center gap-1.5 rounded-full border bg-muted px-2.5 py-1 text-xs font-medium text-muted-foreground sm:flex"
            >
              <Database className="size-3" /> Static demo
            </button>
          </Tip>
        ) : null}
        <Tip label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}>
          <Button variant="ghost" size="icon" onClick={toggle} aria-label="Toggle dark mode">
            {theme === "dark" ? <Sun className="size-4" /> : <Moon className="size-4" />}
          </Button>
        </Tip>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button variant="ghost" size="icon" className="md:hidden" aria-label="Open menu">
              <Menu className="size-4" />
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-52">
            {NAV.map((item) => (
              <DropdownMenuItem key={item.to} asChild>
                <Link to={item.to} className="flex items-center gap-2">
                  <item.icon className="size-4" /> {item.label}
                </Link>
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
