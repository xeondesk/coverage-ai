; Haskell tags for repomap
; Based on tree-sitter-haskell grammar patterns

; Function definitions
(function
  name: (variable) @name.definition.function) @definition.function

; Data type definitions
(data_type
  name: (name) @name.definition.class) @definition.class

; Type synonym definitions
(type_synomym
  name: (name) @name.definition.type) @definition.type

; Class definitions
(class
  name: (name) @name.definition.class) @definition.class

; Newtype definitions
(newtype
  name: (name) @name.definition.class) @definition.class

; Instance definitions
(instance
  name: (name) @name.definition.class) @definition.class

; Module header
(header
  module: (module
    (module_id) @name.definition.module)) @definition.module

; References to variables
(variable) @ref
