"""Cutline Studio — ManimCE Explainer Starter.

Render with:
    manim -pqh templates/manim/explainer.py StudioExplainer
"""

from manim import Circle, Create, FadeIn, FadeOut, Scene, Square, Text, Transform


class StudioExplainer(Scene):
    def construct(self) -> None:
        title = Text("Deterministic Motion", font_size=56)
        self.play(FadeIn(title, shift=[0, 0.3, 0]))
        self.wait(0.8)

        shape = Circle(radius=1.4)
        target = Square(side_length=2.4)
        self.play(FadeOut(title), Create(shape))
        self.play(Transform(shape, target))
        self.wait(1.0)
