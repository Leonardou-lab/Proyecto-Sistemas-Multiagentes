//fondo del mar inspirado en fondo de bikini, flores y burbujas detras del canvas,
//el canvas se limpia transparente y la niebla usa el mismo color del agua

import type { Color } from '../libs/color.ts';

const FLOWER_COLORS = ['#b9f3a9', '#82e0d2', '#d2b8f5', '#f8b4d2', '#acdff8', '#f5e99c'];
const FLOWER_COUNT = 16;
const BUBBLE_COUNT = 18;

let ocean: HTMLDivElement;

const toCss = ([r, g, b]: Color): string => `rgb(${r * 255} ${g * 255} ${b * 255})`;

function addPiece(className: string, seconds: number): HTMLDivElement {
    const piece = document.createElement('div');
    piece.className = className;
    piece.style.left = `${Math.random() * 100}%`;
    piece.style.scale = String(0.5 + Math.random());
    piece.style.animationDuration = `${seconds}s`;
    piece.style.animationDelay = `-${Math.random() * seconds}s`;
    ocean.appendChild(piece);
    return piece;
}

export function setupOcean(dayWater: Color, nightWater: Color): void {
    ocean = document.createElement('div');
    ocean.className = 'ocean';
    ocean.style.setProperty('--day-water', toCss(dayWater));
    ocean.style.setProperty('--night-water', toCss(nightWater));
    document.body.prepend(ocean);
    for (let i = 0; i < FLOWER_COUNT; i++) {
        const flower = addPiece('ocean-flower', 20 + Math.random() * 25);
        flower.style.top = `${Math.random() * 100}%`;
        flower.style.setProperty('--petal', FLOWER_COLORS[i % FLOWER_COLORS.length]);
    }
    for (let i = 0; i < BUBBLE_COUNT; i++) {
        addPiece('ocean-bubble', 8 + Math.random() * 10);
    }
}

export function setOceanNight(amount: number): void {
    ocean.style.setProperty('--night', String(amount));
}
