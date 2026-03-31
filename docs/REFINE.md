You are a senior full-stack engineer, robotics software architect, and UI/UX designer.

I am refining an existing project called "Emoti".
The project has already started. Do not rebuild it from scratch.
Your job is to refine the product definition, improve UI/UX, simplify the architecture where possible, and make implementation more systematic and realistic.

Project summary:
- Users authenticate with username, password, and face ID.
- Admin users can manage users.
- User emotion is detected through webcam using a DeepFace pre-trained model.
- The detected emotion is reflected in the OLED eyes of the robot.
- An IP Webcam stream is displayed in the dashboard.
- The robot car is controllable from the dashboard using a phone-style controller / directional controls.
- All wireless communication must be encrypted for security.

What I need:
1. Refine this into a realistic and well-scoped system.
2. Keep the project practical and buildable with my current progress.
3. Improve the UI/UX so it feels modern, simple, and robotics-focused.
4. Remove unnecessary complexity.
5. Make the system architecture more systematic.

Please produce the output in this structure:

A. Refined product overview
- What Emoti is
- Who it is for
- What problem it solves

B. Core modules
- Authentication module
- Admin management module
- Emotion detection module
- Robot eye expression module
- Live stream dashboard module
- Robot control module
- Secure communication module

C. Recommended MVP scope
- Which features are essential for version 1
- Which features should be postponed for version 2

D. UI/UX redesign suggestions
- Dashboard layout
- Login flow
- Admin panel layout
- Robot control screen
- Emotion status display
- Mobile responsiveness
- Visual design direction

E. System architecture
- Frontend
- Backend/API
- Emotion detection service
- Robot communication layer
- Database
- Security/encryption layer

F. Development roadmap
- Phase 1
- Phase 2
- Phase 3
- Phase 4

G. Risks and simplifications
- What is technically risky
- What should be simplified
- What can be mocked or simulated during development

Important constraints:
- Do not overengineer.
- Keep the design realistic for a student/indie engineering project.
- Prefer simple, maintainable architecture.
- Prioritize good UX and reliable core features over fancy extras.
- Assume the project already has some code and should be improved incrementally.

At the end, provide:
1. A one-paragraph polished project description
2. A concise feature list for presentation/demo use
3. A recommended next implementation step