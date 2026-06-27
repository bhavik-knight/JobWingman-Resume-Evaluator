#let raw-data = sys.inputs.at("data", default: "{}")
#let resume = json.decode(raw-data)

#set page(
  paper: "us-letter",
  margin: (x: 1.5cm, y: 1.5cm),
)
#set text(
  font: "Liberation Sans",
  size: 10pt,
)

// Helper to check and display fields safely
#let name = resume.at("name", default: "Candidate Name")
#let email = resume.at("email", default: "")
#let phone = resume.at("phone", default: "")
#let summary = resume.at("summary", default: ())
#let education = resume.at("education", default: ())
#let experience = resume.at("experience", default: ())
#let volunteer = resume.at("volunteer", default: ())
#let projects = resume.at("projects", default: ())
#let skills = resume.at("skills", default: ())

#align(center)[
  #text(size: 18pt, weight: "bold")[#name] \
  #text(size: 10pt)[#email #if phone != "" [ | #phone]]
]

#v(8pt)

#show heading: it => [
  #set text(weight: "bold", size: 11pt)
  #block(width: 100%, inset: (bottom: 4pt), stroke: (bottom: 0.5pt + gray))[#it.body]
]

#if type(summary) == "array" and summary.len() > 0 [
  = Professional Summary
  #for item in summary [
    #text(size: 9.5pt)[#item] \
  ]
  #v(8pt)
] else if type(summary) == "string" and summary != "" [
  = Professional Summary
  #text(size: 9.5pt)[#summary]
  #v(8pt)
]

#if experience.len() > 0 [
  = Professional Experience
  #for exp in experience [
    #let role = exp.at("role", default: "")
    #let company = exp.at("company", default: "")
    #let duration = exp.at("duration", default: "")
    #let desc = exp.at("description", default: ())
    
    #grid(
      columns: (1fr, auto),
      align(left)[*#role* at _[#company]_],
      align(right)[#duration]
    )
    #v(-4pt)
    #if type(desc) == "array" [
      #for bullet in desc [
        - #bullet
      ]
    ] else [
      #text(size: 9pt)[#desc]
    ]
    #v(6pt)
  ]
]

#if projects.len() > 0 [
  = Projects
  #for proj in projects [
    #let title = proj.at("title", default: "")
    #let proj_context = proj.at("context", default: "")
    #let bullets = proj.at("bullets", default: ())
    
    #grid(
      columns: (1fr, auto),
      align(left)[*#title* #if proj_context != "" [(_[#proj_context]_)]],
      align(right)[]
    )
    #v(-4pt)
    #for bullet in bullets [
      - #bullet
    ]
    #v(6pt)
  ]
]

#if volunteer.len() > 0 [
  = Volunteer Experience
  #for vol in volunteer [
    #let role = vol.at("role", default: "")
    #let company = vol.at("company", default: "")
    #let duration = vol.at("duration", default: "")
    #let desc = vol.at("description", default: ())
    
    #grid(
      columns: (1fr, auto),
      align(left)[*#role* at _[#company]_],
      align(right)[#duration]
    )
    #v(-4pt)
    #if type(desc) == "array" [
      #for bullet in desc [
        - #bullet
      ]
    ] else [
      #text(size: 9pt)[#desc]
    ]
    #v(6pt)
  ]
]

#if education.len() > 0 [
  = Education
  #for edu in education [
    #let degree = edu.at("degree", default: "")
    #let school = edu.at("school", default: "")
    #let year = edu.at("year", default: "")
    
    #grid(
      columns: (1fr, auto),
      align(left)[*#degree* \ _[#school]_],
      align(right)[#year]
    )
    #v(4pt)
  ]
]

#if skills.len() > 0 [
  = Technical Skills
  #for skill-cat in skills [
    #if type(skill-cat) == "dictionary" [
      #let cat = skill-cat.at("category", default: "")
      #let items = skill-cat.at("items", default: ())
      #text(size: 9.5pt)[*#cat:* #items.join(", ")] \
    ] else [
      #text(size: 9.5pt)[#skill-cat] \
    ]
  ]
]
